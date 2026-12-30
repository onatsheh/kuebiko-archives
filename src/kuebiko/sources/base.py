"""What every source shares, and the search that runs several of them at once."""

import re
from abc import ABC, abstractmethod
from asyncio import gather, timeout
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import UTC, datetime
from html import unescape
from itertools import zip_longest
from typing import Any, ClassVar

from pydantic import TypeAdapter, ValidationError

from kuebiko.config import Settings
from kuebiko.errors import FetchError, KuebikoError, SkippedError
from kuebiko.extract import extract_text
from kuebiko.http import PoliteClient
from kuebiko.models import (
    ApiAccess,
    Document,
    FetchedPage,
    Hit,
    Query,
    SearchResults,
    canonical_url,
)

TIME_LIMIT_SECONDS = 60
UNREADABLE = "sent an answer that Kuebiko can't read. Its API may have changed."

SOURCES: dict[str, type["BaseSource"]] = {}


def register[S: type["BaseSource"]](source: S) -> S:
    """Make a source available under its name."""
    SOURCES[source.name] = source
    return source


class BaseSource(ABC):
    name: ClassVar[str]
    description: ClassVar[str]
    requires_key: ClassVar[bool] = False
    # The exact documented API URLs. Only these follow the API's terms instead of robots.txt.
    api_endpoints: tuple[str, ...]
    # Replaces the user's general limit when the API has its own.
    requests_per_second: ClassVar[float | None] = None
    # The URL parameter that carries the optional key from [api_keys].
    key_param: ClassVar[str | None] = None
    # What the user must do before this source can run.
    setup_needed: str | None = None

    def __init__(self, client: PoliteClient, settings: Settings) -> None:
        self._client = client
        self._settings = settings

    @abstractmethod
    async def search(self, query: Query) -> list[Hit]:
        """Return up to ``query.limit`` hits, best first."""

    async def fetch(self, hit: Hit) -> Document:
        """Download a hit and extract its text."""
        return to_document(hit, await self._client.get(str(hit.url)))

    async def _call(self, params: Mapping[str, str], endpoint: str | None = None) -> bytes:
        """Call one of the declared endpoints: the first, unless another is given."""
        key = self._settings.api_keys.get(self.name)
        api = ApiAccess(
            endpoints=self.api_endpoints,
            requests_per_second=self.requests_per_second,
            secret_params={self.key_param: key} if self.key_param and key else {},
        )
        page = await self._client.get(endpoint or self.api_endpoints[0], params=params, api=api)
        return page.body

    def _parse[T](self, shape: type[T], body: bytes) -> T:
        try:
            return TypeAdapter(shape).validate_json(body)
        except ValidationError:
            raise FetchError(f"{self.name} {UNREADABLE}") from None


def to_document(hit: Hit, page: FetchedPage) -> Document:
    return Document.create(
        hit=hit,
        text=extract_text(page.body, page.content_type),
        content_type=page.content_type,
        fetched_at=datetime.now(UTC),
    )


async def search_all(sources: Iterable[BaseSource], query: Query) -> SearchResults:
    """Search every source at the same time. One that fails never hides the others."""
    problems: dict[str, str] = {}

    async def run(source: BaseSource) -> list[Hit]:
        try:
            if source.setup_needed:
                raise SkippedError(source.setup_needed)
            async with timeout(TIME_LIMIT_SECONDS):
                return await source.search(query)
        except SkippedError as error:
            problems[source.name] = f"skipped, {error}"
        except KuebikoError as error:
            problems[source.name] = str(error)
        except TimeoutError:
            problems[source.name] = f"took longer than {TIME_LIMIT_SECONDS} seconds."
        except ValidationError:
            problems[source.name] = UNREADABLE
        return []

    found = take_turns(await gather(*map(run, sources)))
    # Captures of one page share a URL, so the capture time is part of what makes a hit unique.
    unique: dict[Any, Hit] = {}
    for hit in found:
        unique.setdefault((canonical_url(hit.url), hit.archived_at), hit)
    return SearchResults(hits=list(unique.values())[: query.limit], problems=problems)


def take_turns(lists: Iterable[Sequence[Hit]]) -> list[Hit]:
    """Merge ranked lists: every first hit, then every second hit, and so on.

    Scores from different services can't be compared, so they are not used here.
    """
    return [hit for turn in zip_longest(*lists) for hit in turn if hit is not None]


def make_hits[T](make: Callable[[T], Hit], results: Iterable[T]) -> list[Hit]:
    """Convert results, leaving out any with a broken link instead of losing them all."""
    hits = []
    for result in results:
        try:
            hits.append(make(result))
        except ValidationError:
            continue
    return hits


def plain_text(html: str) -> str:
    """Remove the highlighting and formatting tags that some APIs put in titles and snippets."""
    return unescape(re.sub(r"</?[a-zA-Z][^>]*>", "", html))
