from datetime import UTC, date, datetime

import pytest
from fakes import FIXTURES, Clock, Web, recorded, sent
from kuebiko.sources.arxiv import Arxiv

from kuebiko.config import Settings
from kuebiko.errors import SkippedError
from kuebiko.http import PoliteClient
from kuebiko.models import Query

HOST, PATH = "export.arxiv.org", "/api/query"


@pytest.fixture
def source(client: PoliteClient, settings: Settings) -> Arxiv:
    return Arxiv(client, settings)


async def test_papers_become_hits(web: Web, source: Arxiv) -> None:
    route = web.page(HOST, PATH, **recorded("arxiv/search.xml"))

    first, second = await source.search(Query(text='"graph kernels" -', limit=2))

    assert sent(route)["search_query"] == 'all:"graph" AND all:"kernels"'
    assert sent(route)["max_results"] == "2"
    assert first.source == "arxiv"
    assert str(first.url) == "https://arxiv.org/abs/1703.02379v3"
    assert first.title == "Global Weisfeiler-Lehman Graph Kernels"
    assert first.snippet is not None
    assert first.snippet.startswith("Most state-of-the-art graph kernels")
    assert first.published == datetime(2017, 3, 7, 13, 57, 55, tzinfo=UTC)
    assert first.doi is None
    assert second.url != first.url


async def test_a_doi_and_wrapped_title_are_read(web: Web, source: Arxiv) -> None:
    body = b"""<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
        <entry><id>http://arxiv.org/abs/1v1</id><title>A long
          title</title><arxiv:doi>10.1/x</arxiv:doi></entry></feed>"""
    web.page(HOST, PATH, content=body, headers={"content-type": "application/atom+xml"})

    [hit] = await source.search(Query(text="x"))

    assert (hit.title, hit.doi, hit.snippet, hit.published) == (
        "A long title",
        "10.1/x",
        None,
        None,
    )


async def test_no_results(web: Web, source: Arxiv) -> None:
    web.page(HOST, PATH, **recorded("arxiv/empty.xml"))

    assert await source.search(Query(text="zxqvjkwpfhbnm")) == []


async def test_dates_limit_the_search(web: Web, source: Arxiv) -> None:
    route = web.page(HOST, PATH, **recorded("arxiv/empty.xml"))

    await source.search(Query(text="x", since=date(2015, 1, 2)))
    assert sent(route)["search_query"].endswith("AND submittedDate:[201501020000 TO 999912312359]")
    await source.search(Query(text="x", until=date(2016, 3, 4)))
    assert sent(route)["search_query"].endswith("AND submittedDate:[000101010000 TO 201603042359]")


async def test_requests_are_three_seconds_apart(web: Web, clock: Clock, source: Arxiv) -> None:
    web.page(HOST, PATH, **recorded("arxiv/empty.xml"))

    await source.search(Query(text="a"))
    await source.search(Query(text="b"))

    assert clock.sleeps == [pytest.approx(3)]


async def test_a_search_without_words_is_skipped(source: Arxiv) -> None:
    with pytest.raises(SkippedError, match="needs words"):
        await source.search(Query(text='"" - ?'))


async def test_fetch_reads_the_pdf(web: Web, source: Arxiv) -> None:
    web.page(HOST, PATH, **recorded("arxiv/search.xml"))
    pdf = (FIXTURES / "two_pages.pdf").read_bytes()
    web.page(
        "arxiv.org",
        "/pdf/1703.02379v3",
        content=pdf,
        headers={"content-type": "application/pdf"},
    )
    [hit, _] = await source.search(Query(text="x"))

    document = await source.fetch(hit)

    assert "Text on the first page" in document.text
    assert document.hit == hit
