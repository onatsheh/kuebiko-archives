"""SearXNG: https://docs.searxng.org/dev/search_api.html"""

from datetime import datetime

from pydantic import BaseModel, HttpUrl

from kuebiko.config import Settings
from kuebiko.errors import FetchError
from kuebiko.http import PoliteClient
from kuebiko.models import Hit, Query
from kuebiko.sources.base import BaseSource, register


class _Result(BaseModel):
    url: str | None = None
    title: str = ""
    content: str = ""
    publishedDate: datetime | None = None
    score: float | None = None


class _Answer(BaseModel):
    results: list[_Result]


@register
class Searxng(BaseSource):
    name = "searxng"
    description = "Live web search through your own SearXNG server"

    def __init__(self, client: PoliteClient, settings: Settings) -> None:
        super().__init__(client, settings)
        if settings.searxng_url:
            self.api_endpoints = (f"{str(settings.searxng_url).rstrip('/')}/search",)
        else:
            self.api_endpoints = ()
            self.setup_needed = "set searxng_url to the address of your SearXNG server."

    async def search(self, query: Query) -> list[Hit]:
        try:
            body = await self._call({"q": query.text, "format": "json"})
        except FetchError as error:
            if error.status != 403:
                raise
            raise FetchError(
                "SearXNG refused to answer. Add json to search.formats in its settings.yml.", 403
            ) from None
        hits = [
            Hit(
                source=self.name,
                url=HttpUrl(result.url),
                title=result.title or result.url,
                snippet=result.content or None,
                published=result.publishedDate,
                score=result.score,
            )
            for result in self._parse(_Answer, body).results
            # Some engines return facts or magnet links instead of web pages.
            if result.url and result.url.startswith(("http://", "https://"))
        ]
        return hits[: query.limit]
