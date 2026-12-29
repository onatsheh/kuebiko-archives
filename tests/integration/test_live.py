"""Tests against real servers. Run them with `uv run pytest -m live`."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import HttpUrl

from kuebiko.config import Settings
from kuebiko.errors import FetchError
from kuebiko.extract import extract_text
from kuebiko.http import PoliteClient
from kuebiko.library import Library
from kuebiko.models import ApiAccess, Document, Hit

pytestmark = pytest.mark.live


async def test_a_page_goes_from_the_web_to_a_library_search(tmp_path: Path) -> None:
    async with PoliteClient(Settings(cache_dir=tmp_path / "cache")) as client:
        page = await client.get("https://www.rfc-editor.org/rfc/rfc9309.html")
    text = extract_text(page.body, page.content_type)
    hit = Hit(source="live", url=HttpUrl(page.url), title="Robots Exclusion Protocol")
    document = Document.create(
        hit=hit, text=text, content_type=page.content_type, fetched_at=datetime.now(UTC)
    )
    with Library(tmp_path / "library.db") as library:
        library.add(document)

    with Library(tmp_path / "library.db") as library:
        [match] = library.search("crawlers robots.txt")

    assert match.doc_id == document.id
    assert "robots.txt" in match.snippet


async def test_a_certificate_for_another_host_is_rejected(tmp_path: Path) -> None:
    """Connecting by IP address must not weaken the certificate check."""
    good, bad = "https://badssl.com/", "https://wrong.host.badssl.com/"
    api = ApiAccess(endpoints=(good, bad))

    async with PoliteClient(Settings(cache_dir=tmp_path / "cache")) as client:
        assert (await client.get(good, api=api)).body
        with pytest.raises(FetchError, match="ConnectError"):
            await client.get(bad, api=api)
