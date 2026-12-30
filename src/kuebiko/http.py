"""The only way out to the network: robots.txt, rate limits, retries and caching.

A request passes through three layers:

1. ``PoliteClient`` checks every hop, including redirects, against robots.txt.
2. The cache answers repeated requests without waiting or touching the network.
3. ``_Network`` waits for the host's turn, adds API keys, checks the address and retries.

API keys are added below the cache because the cache writes URLs and headers to disk.
"""

import random
from asyncio import Lock, get_running_loop, sleep
from collections import defaultdict
from collections.abc import Awaitable, Callable, Mapping
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from ipaddress import IPv6Address, ip_address
from socket import SOCK_STREAM
from time import monotonic
from typing import NamedTuple, Self

import httpx
import structlog
from hishel import AsyncSqliteStorage
from hishel.httpx import AsyncCacheTransport
from protego import Protego
from pydantic import SecretStr

from kuebiko import __version__
from kuebiko.config import Settings
from kuebiko.errors import BlockedError, FetchError
from kuebiko.models import ApiAccess, FetchedPage

log = structlog.get_logger()

ROBOT_NAME = "KuebikoArchives"
REPO_URL = "https://github.com/onatsheh/kuebiko-archives"

ATTEMPTS = 4
MAX_REDIRECTS = 5
MAX_WAIT_SECONDS = 60
TIMEOUT_SECONDS = 30

ALLOWED_TYPES = frozenset(
    {
        "application/atom+xml",
        "application/json",
        "application/pdf",
        "application/rss+xml",
        "application/x-ndjson",
        "application/xhtml+xml",
        "application/xml",
        "text/html",
        "text/plain",
        "text/xml",
    }
)


class _Route(NamedTuple):
    """How the network layer must treat one request."""

    interval: float
    api: ApiAccess | None = None
    send_secrets: bool = False
    any_type: bool = False


class PoliteClient:
    """Fetches pages and APIs within the rules in SPEC section 5."""

    def __init__(self, settings: Settings) -> None:
        self._interval = 1 / settings.requests_per_second
        self._robots: dict[str, Protego | str] = {}
        self._robots_locks: defaultdict[str, Lock] = defaultdict(Lock)
        self._live = AsyncSqliteStorage(
            database_path=settings.cache_dir / "live.db", default_ttl=settings.cache_hours * 3600
        )
        # Captures never change, so they must never expire or be evicted for space.
        self._captures = AsyncSqliteStorage(
            database_path=settings.cache_dir / "captures.db", max_size=None
        )
        contact = f"; {settings.contact_email}" if settings.contact_email else ""
        self._http = httpx.AsyncClient(
            transport=AsyncCacheTransport(_Network(settings.max_body_bytes), storage=self._live),
            headers={"User-Agent": f"{ROBOT_NAME}/{__version__} (+{REPO_URL}{contact})"},
            timeout=TIMEOUT_SECONDS,
        )

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self._http.aclose()
        await self._captures.close()

    async def get(
        self,
        url: str,
        *,
        params: Mapping[str, str] | None = None,
        api: ApiAccess | None = None,
        capture: bool = False,
    ) -> FetchedPage:
        """Fetch a URL, or raise ``FetchError`` saying why it was not fetched.

        ``api`` applies only to the exact endpoints it declares. Set ``capture`` only for an
        archive URL with a fixed timestamp: its response is cached permanently.
        """
        try:
            start = httpx.URL(url).copy_merge_params(params) if params else httpx.URL(url)
        except httpx.InvalidURL as error:
            raise FetchError(f"{url!r} is not a valid URL: {error}.") from None

        async def route(target: httpx.URL) -> _Route:
            if api and _is_declared(target, api):
                interval = 1 / api.requests_per_second if api.requests_per_second else 0
                # A redirect may lead elsewhere, so only the first request carries keys.
                return _Route(interval or self._interval, api, send_secrets=target == start)
            return _Route(await self._check_robots(target))

        final, response = await self._follow(start, route, api, capture)
        if not response.is_success:
            raise FetchError(
                f"{final} answered with HTTP status {response.status_code}.", response.status_code
            )
        return FetchedPage(
            url=str(final),
            content_type=response.headers.get("content-type", ""),
            body=response.content,
        )

    async def _follow(
        self,
        url: httpx.URL,
        route: Callable[[httpx.URL], Awaitable[_Route]],
        api: ApiAccess | None = None,
        capture: bool = False,
    ) -> tuple[httpx.URL, httpx.Response]:
        """Follow redirects one hop at a time, so that no hop skips the checks."""
        storage = self._captures if capture else self._live
        for _ in range(MAX_REDIRECTS + 1):
            if url.scheme not in {"http", "https"} or not url.host:
                raise BlockedError(f"{url} is not a web address. Use an http or https URL.")
            if url.userinfo:
                raise BlockedError(
                    f"The URL for {url.host} contains a login. Kuebiko never signs in to sites."
                )
            request = self._http.build_request(
                "GET",
                url,
                extensions={"kuebiko": await route(url), "caching": {"storage": storage}},
            )
            try:
                response = await self._http.send(request)
            except httpx.HTTPError as error:
                raise FetchError(f"{url.host} sent a broken response: {error}.") from None
            if response.next_request is None:
                return url, response
            url = response.next_request.url
            for name in api.secret_params if api else ():
                # A server can echo the key into its redirect, which would reach the cache.
                url = url.copy_remove_param(name)
        raise FetchError(f"{url.host} redirected more than {MAX_REDIRECTS} times.")

    async def _check_robots(self, url: httpx.URL) -> float:
        """Return the seconds to leave between requests, or raise if the page is off limits."""
        origin = f"{url.scheme}://{url.netloc.decode()}"
        async with self._robots_locks[origin]:
            if origin not in self._robots:
                self._robots[origin] = await self._load_robots(f"{origin}/robots.txt")
        rules = self._robots[origin]
        if isinstance(rules, str):
            raise BlockedError(
                f"{url} was not fetched, because the site's robots.txt could not be read. {rules}"
            )
        if not rules.can_fetch(str(url), ROBOT_NAME):
            raise BlockedError(
                f"The robots.txt of {url.host} does not allow {url}. "
                "Open the page in your browser, or look for an archived copy."
            )
        return max(self._interval, float(rules.crawl_delay(ROBOT_NAME) or 0))

    async def _load_robots(self, url: str) -> Protego | str:
        """Return the host's rules, or the reason they can't be read and nothing may be fetched."""

        async def route(_: httpx.URL) -> _Route:
            return _Route(self._interval, any_type=True)

        try:
            _, response = await self._follow(httpx.URL(url), route)
        except BlockedError:
            raise
        except FetchError as error:
            return str(error)
        if response.status_code == httpx.codes.NOT_FOUND:
            return Protego.parse("")
        if not response.is_success:
            return f"{url} answered with HTTP status {response.status_code}."
        return Protego.parse(response.content.decode("utf-8-sig", "replace"))


class _Network(httpx.AsyncBaseTransport):
    """Sends requests one host at a time, with retries, to addresses it has checked."""

    def __init__(self, max_body_bytes: int) -> None:
        self._max_body_bytes = max_body_bytes
        # Requests go to IP addresses, so a kept connection could be reused for another
        # site on the same server without checking that site's certificate.
        self._http = httpx.AsyncHTTPTransport(limits=httpx.Limits(max_keepalive_connections=0))
        self._locks: defaultdict[str, Lock] = defaultdict(Lock)
        self._last_request: dict[str, float] = {}

    async def aclose(self) -> None:
        await self._http.aclose()

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        route: _Route = request.extensions["kuebiko"]
        host = request.url.host
        for attempt in range(ATTEMPTS):
            await self._wait_for_turn(host, route.interval)
            delay = 2**attempt * random.uniform(0.5, 1.5)
            status = None
            # This URL has no key yet, so it is safe to log.
            log.info("request", url=str(request.url), attempt=attempt + 1)
            try:
                response = await self._send(request, route, attempt)
            except httpx.RequestError as error:
                problem = f"could not be reached ({type(error).__name__})"
            else:
                status = response.status_code
                if status != httpx.codes.TOO_MANY_REQUESTS and status < 500:
                    return response
                problem = f"answered with HTTP status {status}"
                delay = _retry_after(response) or delay
            if delay > MAX_WAIT_SECONDS:
                raise FetchError(
                    f"{host} asked Kuebiko to wait {delay:.0f} seconds. Try again later.", status
                )
            if attempt < ATTEMPTS - 1:
                log.warning("retrying", host=host, problem=problem, seconds=round(delay, 1))
                await sleep(delay)
        raise FetchError(
            f"{host} {problem} after {ATTEMPTS} attempts. "
            "Check your connection, or try again later.",
            status,
        )

    async def _wait_for_turn(self, host: str, interval: float) -> None:
        # shortcut: limits this process only; share the state on disk if users run several.
        async with self._locks[host]:
            if host in self._last_request:
                delay = self._last_request[host] + interval - monotonic()
                if delay > MAX_WAIT_SECONDS:
                    raise FetchError(
                        f"{host} allows one request every {interval:.0f} seconds. "
                        f"Try again in {delay:.0f} seconds."
                    )
                if delay > 0:
                    log.info("waiting", host=host, seconds=round(delay, 1))
                    await sleep(delay)
            self._last_request[host] = monotonic()

    async def _send(self, request: httpx.Request, route: _Route, attempt: int) -> httpx.Response:
        host = request.url.raw_host.decode()
        addresses = await _resolve(host)
        if route.api is None:
            addresses = [a for a in addresses if _is_public(a)]
            if not addresses:
                raise BlockedError(
                    f"{host} is on a private network, so Kuebiko did not open it. "
                    "Only public web pages can be fetched."
                )
        url, headers = request.url, request.headers.copy()
        if route.api and route.send_secrets:
            if route.api.secret_params:
                url = url.copy_merge_params(_reveal(route.api.secret_params))
            headers.update(_reveal(route.api.secret_headers))
        # Connecting to the checked address, not the name, stops DNS from changing in between.
        # The Host header and the certificate check still use the name.
        pinned = httpx.Request(
            "GET",
            url.copy_with(host=addresses[attempt % len(addresses)]),
            headers=headers,
            extensions={"timeout": request.extensions["timeout"], "sni_hostname": host},
        )
        response = await self._http.handle_async_request(pinned)
        try:
            return httpx.Response(
                response.status_code,
                headers=_without_encoding(response.headers),
                content=await self._read(response, host, route) if response.is_success else b"",
            )
        finally:
            await response.aclose()

    async def _read(self, response: httpx.Response, host: str, route: _Route) -> bytes:
        content_type = response.headers.get("content-type", "").partition(";")[0].strip().lower()
        if not route.any_type and content_type not in ALLOWED_TYPES:
            raise FetchError(
                f"{host} sent {content_type or 'content of an unknown type'}, which Kuebiko can't "
                "read. It reads HTML, PDF, plain text, JSON and XML."
            )
        body = bytearray()
        # aiter_bytes decompresses, so this also stops small files that expand to huge ones.
        async for chunk in response.aiter_bytes():
            body += chunk
            if len(body) > self._max_body_bytes:
                raise FetchError(
                    f"The file from {host} is larger than {self._max_body_bytes:,} bytes. "
                    "To allow larger files, raise max_body_bytes in your settings."
                )
        return bytes(body)


async def _resolve(host: str) -> list[str]:
    try:
        found = await get_running_loop().getaddrinfo(host, None, type=SOCK_STREAM)
    except OSError:
        raise httpx.ConnectError("name lookup failed") from None
    return [str(entry[4][0]) for entry in found]


def _is_public(address: str) -> bool:
    ip = ip_address(address)
    if isinstance(ip, IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


def _is_declared(url: httpx.URL, api: ApiAccess) -> bool:
    """Match everything but the query exactly, so nothing near an endpoint is exempt."""
    plain = url.copy_with(query=None, fragment=None)
    return any(plain == httpx.URL(endpoint) for endpoint in api.endpoints)


def _reveal(secrets: Mapping[str, SecretStr]) -> dict[str, str]:
    return {name: secret.get_secret_value() for name, secret in secrets.items()}


def _without_encoding(headers: httpx.Headers) -> list[tuple[str, str]]:
    """Drop headers that describe the compressed body, which is stored decompressed."""
    dropped = {"content-encoding", "content-length", "transfer-encoding"}
    return [(name, value) for name, value in headers.multi_items() if name not in dropped]


def _retry_after(response: httpx.Response) -> float | None:
    value = response.headers.get("retry-after", "")
    if value.isdecimal():
        return float(value)
    try:
        when = parsedate_to_datetime(value)
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    return max(0.0, (when - datetime.now(UTC)).total_seconds())
