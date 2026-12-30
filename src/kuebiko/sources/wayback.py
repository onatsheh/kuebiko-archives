"""Wayback Machine: https://github.com/internetarchive/wayback/tree/master/wayback-cdx-server"""

import re
from datetime import UTC, date, datetime

from pydantic import HttpUrl

from kuebiko.errors import FetchError, SkippedError
from kuebiko.models import Document, Hit, Query
from kuebiko.sources.base import UNREADABLE, BaseSource, register, to_document

ADDRESS = re.compile(r"(https?://)?([\w-]+\.)+[^\W\d_]{2,}(:\d+)?([/?#]\S*)?", re.IGNORECASE)
CAPTURE = re.compile(r"https://web\.archive\.org/web/(\d{14})id_/")


@register
class Wayback(BaseSource):
    name = "wayback"
    description = "Old and deleted versions of web pages, by address"
    api_endpoints = ("https://web.archive.org/cdx/search/cdx",)
    # The Internet Archive publishes no limit. The `wayback` library uses this rate, which it
    # sets at 80% of the real limit because the Archive asked it to.
    requests_per_second = 24 / 60

    async def search(self, query: Query) -> list[Hit]:
        """List the captures of an address, newest first, skipping unchanged ones."""
        # A negative limit asks for the newest captures.
        params = {"collapse": "digest", "limit": str(-query.limit)}
        if query.since:
            params["from"] = f"{query.since:%Y%m%d}"
        if query.until:
            params["to"] = f"{query.until:%Y%m%d}"
        return (await self._captures(query.text, params))[::-1]

    async def closest(self, address: str, day: date) -> Hit | None:
        """Return the capture nearest to a day, or None if the page was never archived."""
        params = {"sort": "closest", "closest": f"{day:%Y%m%d}", "limit": "1"}
        return next(iter(await self._captures(address, params)), None)

    async def fetch(self, hit: Hit) -> Document:
        # "id_" asks for the page as it was archived, without the Wayback toolbar.
        url = f"https://web.archive.org/web/{hit.archived_at:%Y%m%d%H%M%S}id_/{hit.url}"
        page = await self._client.get(url, capture=True)
        # The archive may redirect to another capture, so take the date from where it led.
        served = CAPTURE.match(page.url)
        if not served:
            raise FetchError(f"The archived copy of {hit.url} only leads to the live web.")
        return to_document(hit.model_copy(update={"archived_at": _time(served[1])}), page)

    async def _captures(self, address: str, params: dict[str, str]) -> list[Hit]:
        address = address.strip()
        try:
            if not ADDRESS.fullmatch(address):
                raise ValueError
            url = HttpUrl(address if "://" in address else f"http://{address}")
        except ValueError:
            raise SkippedError("it needs a web address such as example.com, not words.") from None
        body = await self._call(
            {
                "url": str(url),
                "output": "json",
                "fl": "timestamp",
                "filter": "statuscode:200",
                **params,
            }
        )
        rows = self._parse(list[tuple[str]], body)
        # Keep the address as typed: archived ones can contain other people's logins.
        try:
            return [
                Hit(source=self.name, url=url, title=address, archived_at=_time(stamp))
                for (stamp,) in rows[1:]
            ]
        except ValueError:
            raise FetchError(f"{self.name} {UNREADABLE}") from None


def capture_link(hit: Hit) -> str:
    """The address where a reader can open a capture in a browser."""
    return f"https://web.archive.org/web/{hit.archived_at:%Y%m%d%H%M%S}/{hit.url}"


def _time(stamp: str) -> datetime:
    return datetime.strptime(stamp, "%Y%m%d%H%M%S").replace(tzinfo=UTC)
