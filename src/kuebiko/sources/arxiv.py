"""arXiv: https://info.arxiv.org/help/api/user-manual.html"""

# Python's parser refuses entity bombs and never loads external entities.
from xml.etree import ElementTree

from pydantic import HttpUrl

from kuebiko.errors import FetchError, SkippedError
from kuebiko.models import Document, Hit, Query
from kuebiko.sources.base import UNREADABLE, BaseSource, register, to_document

NAMESPACES = {"atom": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}


@register
class Arxiv(BaseSource):
    name = "arxiv"
    description = "Preprints in physics, mathematics, computer science and more, with full PDFs"
    api_endpoints = ("https://export.arxiv.org/api/query",)
    requests_per_second = 1 / 3  # https://info.arxiv.org/help/api/tou.html

    async def search(self, query: Query) -> list[Hit]:
        words = [w for w in query.text.replace('"', " ").split() if any(map(str.isalnum, w))]
        if not words:
            raise SkippedError("it needs words to search for.")
        terms = [f'all:"{word}"' for word in words]
        if query.since or query.until:
            since = f"{query.since:%Y%m%d}" if query.since else "00010101"
            until = f"{query.until:%Y%m%d}" if query.until else "99991231"
            terms.append(f"submittedDate:[{since}0000 TO {until}2359]")
        body = await self._call(
            {"search_query": " AND ".join(terms), "max_results": str(query.limit)}
        )
        try:
            feed = ElementTree.fromstring(body)
        except ElementTree.ParseError:
            raise FetchError(f"{self.name} {UNREADABLE}") from None
        return [_hit(entry) for entry in feed.iterfind("atom:entry", NAMESPACES)]

    async def fetch(self, hit: Hit) -> Document:
        """Read the full paper. The hit links to its summary page, which suits a reader better."""
        pdf = str(hit.url).replace("/abs/", "/pdf/", 1)
        return to_document(hit, await self._client.get(pdf))


def _hit(entry: ElementTree.Element) -> Hit:
    def text(tag: str) -> str:
        return " ".join(entry.findtext(tag, "", NAMESPACES).split())

    return Hit.model_validate(
        {
            "source": Arxiv.name,
            "url": HttpUrl(text("atom:id").replace("http://", "https://", 1)),
            "title": text("atom:title"),
            "snippet": text("atom:summary") or None,
            "published": text("atom:published") or None,
            "doi": text("arxiv:doi") or None,
        }
    )
