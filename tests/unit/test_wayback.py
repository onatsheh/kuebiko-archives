import time
from datetime import UTC, date, datetime

import pytest
from fakes import Clock, Web, recorded, sent

from kuebiko.config import Settings
from kuebiko.errors import FetchError, SkippedError
from kuebiko.http import PoliteClient
from kuebiko.models import Query
from kuebiko.sources.wayback import Wayback

HOST, CDX = "web.archive.org", "/cdx/search/cdx"


@pytest.fixture
def source(client: PoliteClient, settings: Settings) -> Wayback:
    return Wayback(client, settings)


async def test_captures_become_hits_newest_first(web: Web, source: Wayback) -> None:
    route = web.page(HOST, CDX, **recorded("wayback/captures.json"))

    hits = await source.search(Query(text=" example.com ", limit=3))

    assert sent(route)["url"] == "http://example.com/"
    assert sent(route)["limit"] == "-3"
    assert "from" not in sent(route)
    assert [hit.archived_at for hit in hits] == [
        datetime(2026, 12, 29, 20, 19, 36, tzinfo=UTC),
        datetime(2026, 12, 24, 8, 39, 16, tzinfo=UTC),
        datetime(2026, 12, 24, 3, 10, 43, tzinfo=UTC),
    ]
    assert hits[0].source == "wayback"
    assert str(hits[0].url) == "http://example.com/"
    assert hits[0].title == "example.com"


async def test_dates_limit_the_captures(web: Web, source: Wayback) -> None:
    route = web.page(HOST, CDX, **recorded("wayback/captures.json"))

    await source.search(Query(text="a.test", since=date(2010, 1, 2), until=date(2011, 3, 4)))

    assert (sent(route)["from"], sent(route)["to"]) == ("20100102", "20110304")


@pytest.mark.parametrize(
    "address",
    ["example.com", "https://example.com/a?b=c", "sub.example.co.uk/x", "a.test:8080", "京都.jp"],
)
async def test_addresses_are_looked_up(web: Web, source: Wayback, address: str) -> None:
    route = web.page(HOST, CDX, text="[]", headers={"content-type": "application/json"})

    assert await source.search(Query(text=address)) == []
    assert route.called


@pytest.mark.parametrize(
    "words", ["kyoto protocol", "kyoto", "3.14", "ftp://a.test/", "http://u:p@a.test/", "http://"]
)
async def test_words_are_skipped(source: Wayback, words: str) -> None:
    with pytest.raises(SkippedError, match="needs a web address"):
        await source.search(Query(text=words))


async def test_closest_capture(web: Web, source: Wayback) -> None:
    route = web.page(HOST, CDX, **recorded("wayback/closest.json"))

    hit = await source.closest("example.com", date(2010, 6, 1))

    assert (sent(route)["sort"], sent(route)["closest"]) == ("closest", "20100601")
    assert hit is not None
    assert hit.archived_at == datetime(2010, 6, 1, 23, 33, 14, tzinfo=UTC)


async def test_page_that_was_never_archived(web: Web, source: Wayback) -> None:
    web.page(HOST, CDX, text="[]", headers={"content-type": "application/json"})

    assert await source.closest("example.com", date(2010, 6, 1)) is None


async def test_fetch_stores_the_date_of_the_capture_that_was_served(
    web: Web, source: Wayback
) -> None:
    web.page(HOST, CDX, **recorded("wayback/closest.json"))
    web.page(
        HOST,
        "/web/20100601233314id_/http://example.com/",
        status_code=302,
        headers={"location": "/web/20100602000000id_/http://example.com/"},
    )
    served = web.page(
        HOST, "/web/20100602000000id_/http://example.com/", text="<html><p>The old page.</p></html>"
    )
    hit = await source.closest("example.com", date(2010, 6, 1))
    assert hit is not None

    document = await source.fetch(hit)

    assert document.text == "The old page."
    assert document.hit.archived_at == datetime(2010, 6, 2, tzinfo=UTC)
    assert str(document.hit.url) == "http://example.com/"
    assert served.call_count == 1


async def test_a_redirect_to_the_live_web_is_not_a_capture(web: Web, source: Wayback) -> None:
    web.page(HOST, CDX, **recorded("wayback/closest.json"))
    web.page(
        HOST,
        "/web/20100601233314id_/http://example.com/",
        status_code=302,
        headers={"location": "http://example.com/"},
    )
    web.page("example.com", "/", text="<p>Today's page.</p>")
    hit = await source.closest("example.com", date(2010, 6, 1))
    assert hit is not None

    with pytest.raises(FetchError, match="live web"):
        await source.fetch(hit)


async def test_a_capture_is_kept_permanently(
    web: Web, source: Wayback, monkeypatch: pytest.MonkeyPatch
) -> None:
    web.page(HOST, CDX, **recorded("wayback/closest.json"))
    capture = web.page(
        HOST, "/web/20100601233314id_/http://example.com/", text="<html><p>Old.</p></html>"
    )
    hit = await source.closest("example.com", date(2010, 6, 1))
    assert hit is not None

    await source.fetch(hit)
    later = time.time() + 25 * 3600
    monkeypatch.setattr(time, "time", lambda: later)
    await source.fetch(hit)

    assert capture.call_count == 1


async def test_requests_are_two_and_a_half_seconds_apart(
    web: Web, clock: Clock, source: Wayback
) -> None:
    web.page(HOST, CDX, text="[]", headers={"content-type": "application/json"})

    await source.search(Query(text="a.test"))
    await source.search(Query(text="b.test"))

    assert clock.sleeps == [pytest.approx(2.5)]
