from datetime import date, datetime
from pathlib import Path

from fakes import Web, recorded, sent
from pydantic import SecretStr

from kuebiko.config import Settings
from kuebiko.http import PoliteClient
from kuebiko.models import Query
from kuebiko.sources.openalex import OpenAlex

HOST = "api.openalex.org"


async def test_works_become_hits(web: Web, client: PoliteClient, settings: Settings) -> None:
    route = web.page(HOST, "/works", **recorded("openalex/search.json"))

    open_access, closed, bare = await OpenAlex(client, settings).search(Query(text="kyoto"))

    assert sent(route)["search"] == "kyoto"
    assert sent(route)["per_page"] == "20"
    assert "filter" not in sent(route)
    assert open_access.source == "openalex"
    assert str(open_access.url) == "http://hdl.handle.net/10234/162739"
    assert open_access.title.startswith("Did the Kyoto Protocol fail?")
    assert open_access.snippet == (
        "In this paper, we empirically investigate the impact of the Kyoto Protocol on CO2emissions"
    )
    assert open_access.published == datetime(2015, 3, 16)
    assert open_access.doi == "10.1017/s1355770x15000091"
    assert open_access.score == 263.8591
    # Without a free copy, the hit leads to the DOI, or else to OpenAlex's own page.
    assert str(closed.url) == "https://doi.org/10.1007/978-3-662-03925-0"
    assert closed.snippet is None
    assert str(bare.url) == "https://openalex.org/W1565850046"
    assert bare.doi is None


async def test_missing_fields_are_not_an_error(
    web: Web, client: PoliteClient, settings: Settings
) -> None:
    body = b"""{"results": [{"id": "https://openalex.org/W1", "doi": null, "display_name": null,
        "publication_date": null, "relevance_score": null, "best_oa_location":
        {"landing_page_url": null, "pdf_url": "https://a.test/x.pdf"},
        "abstract_inverted_index": null}]}"""
    web.page(HOST, "/works", content=body, headers={"content-type": "application/json"})

    [hit] = await OpenAlex(client, settings).search(Query(text="x"))

    assert (hit.title, hit.published, hit.score) == ("Untitled", None, None)
    assert str(hit.url) == "https://a.test/x.pdf"


async def test_dates_and_a_large_limit(web: Web, client: PoliteClient, settings: Settings) -> None:
    route = web.page(HOST, "/works", **recorded("openalex/search.json"))
    source = OpenAlex(client, settings)

    await source.search(Query(text="x", since=date(2015, 1, 2), until=date(2016, 3, 4), limit=5000))

    assert sent(route)["filter"] == (
        "from_publication_date:2015-01-02,to_publication_date:2016-03-04"
    )
    assert sent(route)["per_page"] == "200"


def files(folder: Path) -> bytes:
    return b"".join(path.read_bytes() for path in folder.iterdir())


async def test_the_key_is_sent_but_never_stored(web: Web, tmp_path: Path) -> None:
    route = web.page(HOST, "/works", **recorded("openalex/search.json"))
    settings = Settings(cache_dir=tmp_path, api_keys={"openalex": SecretStr("s3cret-key")})

    async with PoliteClient(settings) as client:
        await OpenAlex(client, settings).search(Query(text="x"))

    assert sent(route)["api_key"] == "s3cret-key"
    stored = files(tmp_path)
    assert b"openalex" in stored
    assert b"s3cret-key" not in stored
