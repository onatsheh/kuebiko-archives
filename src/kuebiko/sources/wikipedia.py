"""Wikipedia: https://www.mediawiki.org/wiki/API:Search"""

from urllib.parse import quote

from pydantic import BaseModel, HttpUrl

from kuebiko.config import LANGUAGE_CODES_URL, Settings
from kuebiko.errors import FetchError
from kuebiko.http import PoliteClient
from kuebiko.models import Hit, Query
from kuebiko.sources.base import BaseSource, plain_text, register, take_turns

MAX_RESULTS = 500


class _Page(BaseModel):
    title: str
    snippet: str


class _Results(BaseModel):
    search: list[_Page]


class _Answer(BaseModel):
    query: _Results


@register
class Wikipedia(BaseSource):
    name = "wikipedia"
    description = "Encyclopedia articles in the languages you choose"

    def __init__(self, client: PoliteClient, settings: Settings) -> None:
        super().__init__(client, settings)
        self.api_endpoints = tuple(map(_endpoint, settings.wikipedia_langs))

    async def search(self, query: Query) -> list[Hit]:
        # One language at a time, because Wikimedia asks for few requests at once.
        found = [await self._search(lang, query) for lang in self._settings.wikipedia_langs]
        return take_turns(found)

    async def _search(self, lang: str, query: Query) -> list[Hit]:
        params = {
            "action": "query",
            "list": "search",
            "srsearch": query.text,
            "srlimit": str(min(query.limit, MAX_RESULTS)),
            "srprop": "snippet",
            "format": "json",
            "formatversion": "2",
        }
        try:
            body = await self._call(params, _endpoint(lang))
        except FetchError as error:
            if error.status:
                raise
            raise FetchError(
                f"{error} If other sites work, check that {lang!r} is a language code "
                f"in {LANGUAGE_CODES_URL}"
            ) from None
        return [
            Hit(
                source=self.name,
                url=HttpUrl(f"https://{lang}.wikipedia.org/wiki/{_path(page.title)}"),
                title=page.title,
                snippet=plain_text(page.snippet) or None,
                language=lang,
            )
            for page in self._parse(_Answer, body).query.search
        ]


def _endpoint(lang: str) -> str:
    return f"https://{lang}.wikipedia.org/w/api.php"


def _path(title: str) -> str:
    return quote(title.replace(" ", "_"), safe="/:@!$()*,;'")
