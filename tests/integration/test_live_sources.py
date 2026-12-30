"""Each source against its real service, to notice when an API changes."""

from collections.abc import AsyncIterator
from datetime import date
from pathlib import Path

import pytest

from kuebiko.config import Settings
from kuebiko.http import PoliteClient
from kuebiko.models import Query
from kuebiko.sources import SOURCES
from kuebiko.sources.wayback import Wayback

pytestmark = pytest.mark.live


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(cache_dir=tmp_path / "cache", wikipedia_langs=("en", "ja"))


@pytest.fixture
async def client(settings: Settings) -> AsyncIterator[PoliteClient]:
    async with PoliteClient(settings) as client:
        yield client


@pytest.mark.parametrize("name", ["openalex", "arxiv", "wikipedia"])
async def test_a_search_finds_something(
    name: str, client: PoliteClient, settings: Settings
) -> None:
    hits = await SOURCES[name](client, settings).search(Query(text="carbon", limit=3))

    assert len(hits) == (6 if name == "wikipedia" else 3)
    assert all(hit.title and hit.source == name for hit in hits)
    if name == "wikipedia":
        assert {hit.language for hit in hits} == {"en", "ja"}


async def test_an_old_page_can_be_opened(client: PoliteClient, settings: Settings) -> None:
    source = Wayback(client, settings)

    hit = await source.closest("example.com", date(2010, 6, 1))
    assert hit is not None
    document = await source.fetch(hit)

    assert document.hit.archived_at is not None
    assert document.hit.archived_at.year == 2010
    assert "example.com" in document.text
