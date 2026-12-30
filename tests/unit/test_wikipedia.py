import httpx
import pytest
from fakes import Web, recorded, sent
from kuebiko.sources.wikipedia import Wikipedia

from kuebiko.config import Settings
from kuebiko.errors import FetchError
from kuebiko.http import PoliteClient
from kuebiko.models import Query

API = "/w/api.php"


def wikipedia(client: PoliteClient, settings: Settings, *langs: str) -> Wikipedia:
    return Wikipedia(client, settings.model_copy(update={"wikipedia_langs": langs}))


async def test_english_is_the_default(web: Web, client: PoliteClient, settings: Settings) -> None:
    route = web.page("en.wikipedia.org", API, **recorded("wikipedia/en.json"))

    hits = await Wikipedia(client, settings).search(Query(text="kyoto protocol", limit=900))

    assert sent(route)["srsearch"] == "kyoto protocol"
    assert sent(route)["srlimit"] == "500"
    assert hits[0].source == "wikipedia"
    assert hits[0].language == "en"
    assert hits[0].title == "Kyoto Protocol"
    assert str(hits[0].url) == "https://en.wikipedia.org/wiki/Kyoto_Protocol"
    assert hits[0].snippet is not None
    assert hits[0].snippet.startswith("The Kyoto Protocol (Japanese: 京都議定書")


async def test_languages_take_turns_and_are_labelled(
    web: Web, client: PoliteClient, settings: Settings
) -> None:
    web.page("en.wikipedia.org", API, **recorded("wikipedia/en.json"))
    web.page("ja.wikipedia.org", API, **recorded("wikipedia/ja.json"))

    hits = await wikipedia(client, settings, "ja", "en").search(Query(text="x"))

    assert [hit.language for hit in hits] == ["ja", "en", "ja", "en"]
    assert hits[0].title == "京都議定書"
    assert hits[0].url.unicode_string() == (
        "https://ja.wikipedia.org/wiki/%E4%BA%AC%E9%83%BD%E8%AD%B0%E5%AE%9A%E6%9B%B8"
    )


async def test_odd_titles_make_working_links(
    web: Web, client: PoliteClient, settings: Settings
) -> None:
    body = b'{"query": {"search": [{"title": "50% off? AC/DC #1", "snippet": "a &lt; b &amp; c"}]}}'
    web.page("en.wikipedia.org", API, content=body, headers={"content-type": "application/json"})

    [hit] = await Wikipedia(client, settings).search(Query(text="x"))

    assert str(hit.url) == "https://en.wikipedia.org/wiki/50%25_off%3F_AC/DC_%231"
    assert hit.snippet == "a < b & c"


async def test_unknown_language_is_named(
    web: Web, client: PoliteClient, settings: Settings
) -> None:
    web.on("zz.wikipedia.org", API).mock(side_effect=httpx.ConnectError("no such host"))

    with pytest.raises(FetchError, match=r"'zz'.*List_of_Wikipedias"):
        await wikipedia(client, settings, "zz").search(Query(text="x"))
