from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import HttpUrl, ValidationError

from kuebiko.models import Document, Hit, Query, canonical_url

NOW = datetime(2026, 1, 2, tzinfo=UTC)


def make_document(
    url: str = "https://example.org/a", text: str = "text", archived_at: datetime | None = None
) -> Document:
    hit = Hit(source="test", url=HttpUrl(url), title="Title", archived_at=archived_at)
    return Document.create(hit=hit, text=text, content_type="text/html", fetched_at=NOW)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("HTTPS://Example.ORG:443/Path", "https://example.org/Path"),
        ("http://example.org:8080/", "http://example.org:8080/"),
        ("https://example.org/a#section", "https://example.org/a"),
        ("https://example.org/a?utm_source=x&id=2&gclid=1&fbclid=3", "https://example.org/a?id=2"),
        ("https://example.org/a?utm_source=x", "https://example.org/a"),
        ("https://example.org/a?b=2&a=1&empty=", "https://example.org/a?b=2&a=1&empty="),
    ],
)
def test_canonical_url(raw: str, expected: str) -> None:
    assert canonical_url(HttpUrl(raw)) == expected


def test_document_id_ignores_url_noise() -> None:
    noisy = make_document("https://EXAMPLE.org/a?utm_medium=mail#top")

    assert noisy.id == make_document("https://example.org/a").id


def test_document_id_changes_with_text_and_capture_time() -> None:
    ids = {
        make_document().id,
        make_document(text="changed").id,
        make_document(archived_at=NOW).id,
        make_document(archived_at=NOW - timedelta(days=1)).id,
    }

    assert len(ids) == 4


def test_document_id_treats_equal_instants_as_equal() -> None:
    elsewhere = NOW.astimezone(timezone(timedelta(hours=9)))

    assert make_document(archived_at=NOW).id == make_document(archived_at=elsewhere).id


def test_capture_time_needs_a_timezone() -> None:
    with pytest.raises(ValidationError, match="timezone"):
        make_document(archived_at=datetime(2020, 1, 1))


def test_models_are_frozen() -> None:
    query = Query(text="scarecrow")

    with pytest.raises(ValidationError, match="frozen"):
        query.text = "changed"  # type: ignore[misc]


@pytest.mark.parametrize("bad", [{"text": ""}, {"text": "x", "limit": 0}])
def test_query_rejects_useless_values(bad: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Query.model_validate(bad)
