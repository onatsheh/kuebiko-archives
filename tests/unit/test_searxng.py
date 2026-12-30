"""The fixture follows SearXNG's documentation and source code. It was not recorded."""

from datetime import datetime

import pytest
from fakes import Web, recorded, sent
from kuebiko.sources.searxng import Searxng
from pydantic import HttpUrl

from kuebiko.config import Settings
from kuebiko.errors import FetchError
from kuebiko.http import PoliteClient
from kuebiko.models import Query
from kuebiko.sources import search_all

HOST = "127.0.0.1:8080"


def searxng(client: PoliteClient, settings: Settings, url: str = f"http://{HOST}") -> Searxng:
    return Searxng(client, settings.model_copy(update={"searxng_url": HttpUrl(url)}))


async def test_results_become_hits(web: Web, client: PoliteClient, settings: Settings) -> None:
    route = web.page(HOST, "/search", **recorded("searxng/search.json"))

    first, second = await searxng(client, settings).search(Query(text="kyoto protocol"))

    assert sent(route) == {"q": "kyoto protocol", "format": "json"}
    assert first.source == "searxng"
    assert str(first.url) == "https://unfccc.int/kyoto_protocol"
    assert first.title == "What is the Kyoto Protocol?"
    assert first.snippet == "The Kyoto Protocol was adopted on 11 December 1997."
    assert first.published == datetime(2020, 2, 16)
    assert first.score == 3.0
    assert (second.snippet, second.published) == (None, None)


async def test_the_limit_is_respected(web: Web, client: PoliteClient, settings: Settings) -> None:
    web.page(HOST, "/search", **recorded("searxng/search.json"))

    assert len(await searxng(client, settings).search(Query(text="x", limit=1))) == 1


async def test_a_server_in_a_subfolder(web: Web, client: PoliteClient, settings: Settings) -> None:
    route = web.page(HOST, "/searx/search", **recorded("searxng/search.json"))

    await searxng(client, settings, f"http://{HOST}/searx/").search(Query(text="x"))

    assert route.called


async def test_json_turned_off_is_explained(
    web: Web, client: PoliteClient, settings: Settings
) -> None:
    web.page(HOST, "/search", status_code=403)

    with pytest.raises(FetchError, match=r"json.*settings\.yml"):
        await searxng(client, settings).search(Query(text="x"))


async def test_it_is_skipped_until_it_is_set_up(client: PoliteClient, settings: Settings) -> None:
    results = await search_all([Searxng(client, settings)], Query(text="x"))

    assert results.problems["searxng"].startswith("skipped, set searxng_url")
