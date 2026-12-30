"""OpenAlex: https://developers.openalex.org"""

from datetime import datetime

from pydantic import BaseModel, HttpUrl

from kuebiko.models import Hit, Query
from kuebiko.sources.base import BaseSource, make_hits, plain_text, register

MAX_RESULTS = 200


class _Location(BaseModel):
    landing_page_url: str | None
    pdf_url: str | None


class _Work(BaseModel):
    id: str
    doi: str | None
    display_name: str | None
    publication_date: datetime | None
    relevance_score: float | None
    best_oa_location: _Location | None
    abstract_inverted_index: dict[str, list[int]] | None


class _Answer(BaseModel):
    results: list[_Work]


@register
class OpenAlex(BaseSource):
    name = "openalex"
    description = "Scholarly works, with links to free copies"
    api_endpoints = ("https://api.openalex.org/works",)
    key_param = "api_key"

    async def search(self, query: Query) -> list[Hit]:
        params = {
            "search": query.text,
            "per_page": str(min(query.limit, MAX_RESULTS)),
            "select": ",".join(_Work.model_fields),
        }
        dates = [
            f"{name}_publication_date:{day}"
            for name, day in (("from", query.since), ("to", query.until))
            if day
        ]
        if dates:
            params["filter"] = ",".join(dates)
        return make_hits(_hit, self._parse(_Answer, await self._call(params)).results)


def _hit(work: _Work) -> Hit:
    free = work.best_oa_location
    link = (free and (free.pdf_url or free.landing_page_url)) or work.doi or work.id
    return Hit(
        source=OpenAlex.name,
        url=HttpUrl(link),
        title=plain_text(work.display_name or "") or "Untitled",
        snippet=_abstract(work.abstract_inverted_index or {}) or None,
        published=work.publication_date,
        doi=work.doi.removeprefix("https://doi.org/") if work.doi else None,
        score=work.relevance_score,
    )


def _abstract(index: dict[str, list[int]]) -> str:
    """Rebuild the text from OpenAlex's index of each word's positions."""
    words = sorted((position, word) for word, places in index.items() for position in places)
    return " ".join(word for _, word in words)
