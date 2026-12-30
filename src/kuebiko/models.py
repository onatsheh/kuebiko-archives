"""Data shared between modules."""

from datetime import UTC, date, datetime
from hashlib import sha256
from typing import Self
from urllib.parse import urlsplit

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, HttpUrl, SecretStr


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True)


class Query(_Model):
    text: str = Field(min_length=1)
    since: date | None = None
    until: date | None = None
    limit: int = Field(default=20, gt=0)


class Hit(_Model):
    source: str
    url: HttpUrl
    title: str
    snippet: str | None = None
    published: datetime | None = None
    archived_at: AwareDatetime | None = None
    language: str | None = None
    doi: str | None = None
    score: float | None = None


class Document(_Model):
    id: str
    hit: Hit
    text: str
    content_type: str
    fetched_at: AwareDatetime

    @classmethod
    def create(cls, *, hit: Hit, text: str, content_type: str, fetched_at: datetime) -> Self:
        """Build a document whose ID identifies this exact version of the page."""
        archived = hit.archived_at.astimezone(UTC).isoformat() if hit.archived_at else ""
        text_hash = sha256(text.encode()).hexdigest()
        identity = "\n".join((canonical_url(hit.url), archived, text_hash))
        return cls(
            id=sha256(identity.encode()).hexdigest(),
            hit=hit,
            text=text,
            content_type=content_type,
            fetched_at=fetched_at,
        )


class SearchResults(_Model):
    """Merged hits, and what went wrong in each source that gave none."""

    hits: list[Hit]
    problems: dict[str, str]


class Citation(_Model):
    doc_id: str
    quote: str = Field(min_length=1)


def canonical_url(url: HttpUrl) -> str:
    """Return one spelling for URLs that lead to the same page."""
    # HttpUrl has already lowercased the scheme and host and dropped the default port.
    parts = urlsplit(str(url))
    query = "&".join(p for p in parts.query.split("&") if not _is_tracking(p))
    return parts._replace(query=query, fragment="").geturl()


def _is_tracking(parameter: str) -> bool:
    name = parameter.partition("=")[0].lower()
    return name.startswith("utm_") or name in {"gclid", "fbclid"}


class ApiAccess(_Model):
    """A source's documented API: the exact URLs it may call and how."""

    endpoints: tuple[str, ...]
    requests_per_second: float | None = Field(default=None, gt=0)
    secret_params: dict[str, SecretStr] = {}
    secret_headers: dict[str, SecretStr] = {}


class FetchedPage(_Model):
    url: str
    content_type: str
    body: bytes = Field(repr=False)


class LibraryMatch(_Model):
    """The best passage of one stored document for a search."""

    doc_id: str
    title: str
    url: HttpUrl
    snippet: str
    score: float
