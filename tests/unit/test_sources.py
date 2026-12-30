import asyncio
from datetime import UTC, datetime
from typing import Any, ClassVar, Protocol

import httpx
import pytest
from fakes import Web
from pydantic import HttpUrl

from kuebiko.config import Settings, load_settings
from kuebiko.errors import FetchError, SkippedError
from kuebiko.http import PoliteClient
from kuebiko.models import Hit, Query
from kuebiko.sources import SOURCES, BaseSource, search_all

QUERY = Query(text="kyoto", limit=5)


class Fake(BaseSource):
    name: ClassVar[str] = "fake"
    description = "Made-up results."
    api_endpoints = ()
    answer: list[Hit] | Exception

    async def search(self, query: Query) -> list[Hit]:
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def hit(url: str, day: int | None = None) -> Hit:
    archived = datetime(2020, 1, day, tzinfo=UTC) if day else None
    return Hit(source="fake", url=HttpUrl(url), title=url, archived_at=archived)


class Make(Protocol):
    def __call__(self, name: str, answer: list[Hit] | Exception) -> Fake: ...


@pytest.fixture
def make(client: PoliteClient, settings: Settings) -> Make:
    def make(name: str, answer: list[Hit] | Exception) -> Fake:
        source = type(name, (Fake,), {"name": name})(client, settings)
        source.answer = answer
        return source

    return make


def test_every_source_file_is_registered() -> None:
    assert {"arxiv", "openalex", "searxng", "wayback", "wikipedia"} <= SOURCES.keys()
    for name, source in SOURCES.items():
        assert source.name == name
        assert source.description


async def test_sources_take_turns_up_to_the_limit(make: Make) -> None:
    first = make("first", [hit(f"https://a.test/{n}") for n in range(5)])
    second = make("second", [hit("https://b.test/0")])

    results = await search_all([first, second], QUERY.model_copy(update={"limit": 4}))

    assert [h.title for h in results.hits] == [
        "https://a.test/0",
        "https://b.test/0",
        "https://a.test/1",
        "https://a.test/2",
    ]
    assert results.problems == {}


async def test_one_page_is_shown_once_but_every_capture_is_kept(make: Make) -> None:
    first = make("first", [hit("https://a.test/x"), hit("https://a.test/x", 1)])
    second = make("second", [hit("https://a.test/x?utm_source=y"), hit("https://a.test/x", 2)])

    results = await search_all([first, second], QUERY)

    assert [(h.title, h.archived_at and h.archived_at.day) for h in results.hits] == [
        ("https://a.test/x", None),
        ("https://a.test/x", 1),
        ("https://a.test/x", 2),
    ]


async def test_a_failing_source_does_not_hide_the_others(make: Make) -> None:
    good = make("good", [hit("https://a.test/")])
    broken = make("broken", FetchError("a.test is down."))
    skipped = make("skipped", SkippedError("it needs a web address."))
    try:
        hit("not a url")
    except ValueError as error:
        garbled = make("garbled", error)

    results = await search_all([broken, garbled, good, skipped], QUERY)

    assert [h.title for h in results.hits] == ["https://a.test/"]
    assert results.problems["broken"] == "a.test is down."
    assert results.problems["skipped"] == "skipped, it needs a web address."
    assert "can't read" in results.problems["garbled"]


async def test_a_slow_source_is_given_up(make: Make, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("kuebiko.sources.base.TIME_LIMIT_SECONDS", 0.01)
    slow = make("slow", [])

    async def wait(_: Query) -> list[Hit]:
        await asyncio.sleep(5)
        return []

    slow.search = wait

    results = await search_all([slow, make("good", [hit("https://a.test/")])], QUERY)

    assert len(results.hits) == 1
    assert "took longer than" in results.problems["slow"]


async def test_fetch_downloads_a_result_and_extracts_its_text(web: Web, make: Make) -> None:
    web.page("a.test", "/x", text="<html><body><p>The scarecrow knows.</p></body></html>")

    document = await make("fake", []).fetch(hit("https://a.test/x"))

    assert document.text == "The scarecrow knows."
    assert document.content_type == "text/html; charset=utf-8"
    assert document.hit == hit("https://a.test/x")


@pytest.mark.parametrize("name", sorted(SOURCES))
@pytest.mark.parametrize(
    ("answer", "problem"),
    [
        ({"status_code": 500}, "HTTP status 500"),
        ({"text": "oops", "headers": {"content-type": "application/json"}}, "can't read"),
        (
            {"text": '{"error": {"code": "x"}}', "headers": {"content-type": "application/json"}},
            "can't read",
        ),
    ],
    ids=["server error", "not JSON or XML", "unexpected shape"],
)
async def test_every_source_explains_a_bad_answer(
    web: Web, client: PoliteClient, name: str, answer: dict[str, Any], problem: str
) -> None:
    settings = load_settings(searxng_url="http://127.0.0.1:8080")
    web.router.route(path__regex="^(?!/robots.txt)").mock(
        return_value=httpx.Response(**{"status_code": 200, **answer})
    )

    results = await search_all([SOURCES[name](client, settings)], Query(text="example.com"))

    assert results.hits == []
    assert problem in results.problems[name]
