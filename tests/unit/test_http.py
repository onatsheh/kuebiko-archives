import asyncio
import contextlib
import gzip
import socket
import time
from collections.abc import AsyncIterator, Awaitable, Iterator
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from pydantic import SecretStr

from kuebiko.config import Settings
from kuebiko.errors import BlockedError, FetchError
from kuebiko.http import PoliteClient
from kuebiko.models import ApiAccess

PUBLIC_IP = "93.184.215.14"
HTML = {"content-type": "text/html; charset=utf-8"}


class Web:
    """A fake internet: canned pages, DNS answers and robots.txt files, keyed by host name."""

    def __init__(self, router: respx.MockRouter) -> None:
        self.router = router
        self.dns: dict[str, list[list[str]]] = {}
        self.robots: dict[str, httpx.Response | Exception] = {}
        self.robots_requests: list[str] = []
        router.route(path="/robots.txt").mock(side_effect=self._serve_robots)

    def page(self, host: str, path: str = "/", **response: Any) -> respx.Route:
        response = {"status_code": 200, "headers": HTML, "text": "hello", **response}
        if "content" in response:
            del response["text"]
        return self.on(host, path).mock(return_value=httpx.Response(**response))

    def on(self, host: str, path: str) -> respx.Route:
        return self.router.route(path=path, headers={"Host": host})

    def allow(self, host: str, rules: str) -> None:
        self.robots[host] = httpx.Response(200, text=rules)

    def _serve_robots(self, request: httpx.Request) -> httpx.Response:
        host = request.headers["host"]
        self.robots_requests.append(host)
        answer = self.robots.get(host, httpx.Response(404))
        if isinstance(answer, Exception):
            raise answer
        return answer

    def lookup(self, host: str, *_: object, **__: object) -> list[tuple[Any, ...]]:
        if host == "missing.test":
            raise socket.gaierror
        answers = self.dns.get(host, [[PUBLIC_IP]])
        # Each lookup uses the next answer, so a test can change DNS between two lookups.
        addresses = answers.pop(0) if len(answers) > 1 else answers[0]
        if host.replace(".", "").isdigit() or ":" in host:
            addresses = [host]
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0)) for ip in addresses]


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0
        self.sleeps: list[float] = []

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


@pytest.fixture
def web(monkeypatch: pytest.MonkeyPatch) -> Iterator[Web]:
    with respx.mock(assert_all_called=False) as router:
        web = Web(router)
        monkeypatch.setattr(socket, "getaddrinfo", web.lookup)
        yield web


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    clock = Clock()
    monkeypatch.setattr("kuebiko.http.sleep", clock.sleep)
    monkeypatch.setattr("kuebiko.http.monotonic", lambda: clock.now)
    monkeypatch.setattr("kuebiko.http.random.uniform", lambda low, high: 1.0)
    return clock


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(cache_dir=tmp_path / "cache", contact_email="me@example.org")


@pytest.fixture
async def client(web: Web, clock: Clock, settings: Settings) -> AsyncIterator[PoliteClient]:
    async with PoliteClient(settings) as client:
        yield client


# --- Basics


async def test_get_returns_the_page_and_identifies_itself(web: Web, client: PoliteClient) -> None:
    route = web.page("example.org", "/a", text="héllo")

    page = await client.get("https://example.org/a", params={"q": "x y"})

    assert page.body.decode() == "héllo"
    assert page.content_type == "text/html; charset=utf-8"
    assert page.url == "https://example.org/a?q=x+y"
    agent = route.calls.last.request.headers["user-agent"]
    assert agent.startswith("KuebikoArchives/")
    assert "github.com/onatsheh/kuebiko-archives; me@example.org" in agent


@pytest.mark.parametrize("url", ["file:///etc/passwd", "ftp://example.org/a", "/just/a/path"])
async def test_only_web_addresses_are_fetched(client: PoliteClient, url: str) -> None:
    with pytest.raises(BlockedError, match="not a web address"):
        await client.get(url)


async def test_urls_with_a_login_are_refused_without_showing_it(client: PoliteClient) -> None:
    with pytest.raises(BlockedError, match="contains a login") as error:
        await client.get("https://user:hunter2@example.org/")

    assert "hunter2" not in str(error.value)


async def test_invalid_url_is_a_clear_error(client: PoliteClient) -> None:
    with pytest.raises(FetchError, match="not a valid URL"):
        await client.get("https://example.org:port/")


async def test_missing_page_reports_its_status_without_retrying(
    web: Web, client: PoliteClient
) -> None:
    route = web.page("example.org", "/gone", status_code=404)

    with pytest.raises(FetchError, match="404") as error:
        await client.get("https://example.org/gone")

    assert error.value.status == 404
    assert route.call_count == 1


# --- robots.txt


@pytest.mark.parametrize(
    ("rules", "path", "allowed"),
    [
        ("User-agent: *\nDisallow: /private", "/public", True),
        ("User-agent: *\nDisallow: /private", "/private/x", False),
        ("User-agent: *\nDisallow: /*.rdf$", "/books/1.rdf", False),
        ("User-agent: *\nDisallow: /\nAllow: /open", "/open/x", True),
        ("User-agent: *\nDisallow: /\n\nUser-agent: KuebikoArchives\nAllow: /", "/x", True),
        ("User-agent: *\nAllow: /\n\nUser-agent: KuebikoArchives\nDisallow: /", "/x", False),
    ],
)
async def test_robots_rules(
    web: Web, client: PoliteClient, rules: str, path: str, allowed: bool
) -> None:
    web.allow("example.org", rules)
    route = web.page("example.org", path)

    if allowed:
        await client.get(f"https://example.org{path}")
    else:
        with pytest.raises(BlockedError, match=r"robots\.txt of example\.org does not allow"):
            await client.get(f"https://example.org{path}")

    assert route.called is allowed


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        (httpx.Response(403), "HTTP status 403"),
        (httpx.Response(503), "HTTP status 503 after 4 attempts"),
        (httpx.ConnectError("down"), "could not be reached"),
    ],
    ids=["403", "503", "unreachable"],
)
async def test_nothing_is_fetched_when_robots_cannot_be_read(
    web: Web, client: PoliteClient, answer: httpx.Response | Exception, reason: str
) -> None:
    web.robots["example.org"] = answer
    route = web.page("example.org", "/a")

    with pytest.raises(BlockedError, match=rf"robots\.txt could not be read.*{reason}"):
        await client.get("https://example.org/a")

    assert not route.called


async def test_robots_is_read_once_per_host(web: Web, client: PoliteClient) -> None:
    web.page("example.org", "/a")
    web.page("example.org", "/b")

    await client.get("https://example.org/a")
    await client.get("https://example.org/b")

    assert web.robots_requests == ["example.org"]


async def test_crawl_delay_slows_requests_down(
    web: Web, client: PoliteClient, clock: Clock
) -> None:
    web.allow("example.org", "User-agent: *\nCrawl-delay: 15\n")
    web.page("example.org", "/a")
    web.page("example.org", "/b")

    await client.get("https://example.org/a")
    await client.get("https://example.org/b")

    assert clock.sleeps == [15, 15]


async def test_an_extreme_crawl_delay_fails_instead_of_hanging(
    web: Web, client: PoliteClient
) -> None:
    web.allow("example.org", "User-agent: *\nCrawl-delay: 86400\n")
    web.page("example.org", "/a")

    with pytest.raises(FetchError, match="one request every 86400 seconds"):
        await client.get("https://example.org/a")


# --- Declared API endpoints


API = ApiAccess(endpoints=("https://api.test/v1/search",))


async def test_declared_endpoint_does_not_consult_robots(web: Web, client: PoliteClient) -> None:
    web.allow("api.test", "User-agent: *\nDisallow: /")
    web.page("api.test", "/v1/search")

    await client.get("https://api.test/v1/search", params={"q": "x"}, api=API)

    assert web.robots_requests == []


@pytest.mark.parametrize(
    "url",
    [
        "https://api.test/v1/other",
        "https://api.test/v1/search/deeper",
        "https://api.test/v1/searching",
        "https://api.test:8443/v1/search",
        "http://api.test/v1/search",
        "https://api.test.evil.test/v1/search",
    ],
)
async def test_urls_near_an_endpoint_still_follow_robots(
    web: Web, client: PoliteClient, url: str
) -> None:
    host = httpx.URL(url).netloc.decode()
    web.allow(host, "User-agent: *\nDisallow: /")

    with pytest.raises(BlockedError, match="does not allow"):
        await client.get(url, api=API)


async def test_api_can_set_its_own_rate(web: Web, client: PoliteClient, clock: Clock) -> None:
    web.page("api.test", "/v1/search")
    api = API.model_copy(update={"requests_per_second": 10})

    for query in "abc":
        await client.get("https://api.test/v1/search", params={"q": query}, api=api)

    assert clock.sleeps == pytest.approx([0.1, 0.1])


# --- Private addresses


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.1.2.3",
        "172.16.0.1",
        "192.168.1.1",
        "169.254.169.254",
        "100.64.0.1",
        "0.0.0.0",
        "224.0.0.1",
        "::1",
        "fe80::1",
        "fd00::1",
        "::ffff:127.0.0.1",
    ],
)
async def test_private_addresses_are_refused(web: Web, client: PoliteClient, address: str) -> None:
    web.dns["internal.test"] = [[address]]
    literal = f"[{address}]" if ":" in address else address

    for host in ("internal.test", literal):
        with pytest.raises(BlockedError, match="private network"):
            await client.get(f"http://{host}/")

    assert not web.router.calls


async def test_redirect_to_a_private_address_is_refused(web: Web, client: PoliteClient) -> None:
    web.dns["internal.test"] = [["192.168.1.1"]]
    web.page("example.org", "/a", status_code=302, headers={"location": "http://internal.test/"})

    with pytest.raises(BlockedError, match=r"internal\.test is on a private network"):
        await client.get("https://example.org/a")


async def test_declared_endpoint_may_be_local(web: Web, client: PoliteClient) -> None:
    web.dns["localhost"] = [["127.0.0.1"]]
    web.page("localhost:8080", "/search")
    searxng = ApiAccess(endpoints=("http://localhost:8080/search",))

    assert (await client.get("http://localhost:8080/search", api=searxng)).body == b"hello"


async def test_connection_uses_the_checked_address(web: Web, client: PoliteClient) -> None:
    # The lookups for robots.txt and for the page are public; any later one is not.
    web.dns["rebind.test"] = [[PUBLIC_IP], [PUBLIC_IP], ["127.0.0.1"]]
    route = web.page("rebind.test", "/a")

    await client.get("https://rebind.test/a")

    sent = route.calls.last.request
    assert sent.url.host == PUBLIC_IP
    assert sent.headers["host"] == "rebind.test"
    assert sent.extensions["sni_hostname"] == "rebind.test"


async def test_only_public_addresses_of_a_mixed_answer_are_used(
    web: Web, client: PoliteClient
) -> None:
    web.dns["mixed.test"] = [["10.0.0.1", PUBLIC_IP]]
    route = web.page("mixed.test", "/a")

    await client.get("https://mixed.test/a")

    assert route.calls.last.request.url.host == PUBLIC_IP


async def test_retry_tries_the_next_address(web: Web, client: PoliteClient) -> None:
    web.dns["two.test"] = [["2606:2800:21f::1", PUBLIC_IP]]
    route = web.on("two.test", "/v1").mock(
        side_effect=[httpx.ConnectError("no IPv6"), httpx.Response(200, headers=HTML)]
    )

    await client.get("https://two.test/v1", api=ApiAccess(endpoints=("https://two.test/v1",)))

    assert [call.request.url.host for call in route.calls] == ["2606:2800:21f::1", PUBLIC_IP]


async def test_sites_on_one_address_never_share_a_connection(
    monkeypatch: pytest.MonkeyPatch, clock: Clock, settings: Settings
) -> None:
    """Uses a real server on this computer, because mocks replace the connection pool."""
    hosts_by_connection: list[list[str]] = []

    async def serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        hosts: list[str] = []
        hosts_by_connection.append(hosts)
        while request := await reader.readuntil(b"\r\n\r\n"):
            hosts.append(request.decode().lower().split("host: ")[1].split(":")[0])
            writer.write(
                b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: 2\r\n\r\nok"
            )
            await writer.drain()

    server = await asyncio.start_server(
        lambda r, w: _ignore_disconnect(serve(r, w), w), "127.0.0.1", 0
    )
    port = server.sockets[0].getsockname()[1]
    local = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port))]
    monkeypatch.setattr(socket, "getaddrinfo", lambda *_, **__: local)
    urls = [f"http://{name}.test:{port}/" for name in ("one", "two")]

    async with server, PoliteClient(settings) as client:
        for url in urls:
            assert (await client.get(url, api=ApiAccess(endpoints=tuple(urls)))).body == b"ok"

    assert hosts_by_connection == [["one.test"], ["two.test"]]


async def _ignore_disconnect(serving: Awaitable[None], writer: asyncio.StreamWriter) -> None:
    with contextlib.suppress(asyncio.IncompleteReadError, ConnectionError):
        await serving
    writer.close()


# --- Rate limits and retries


async def test_requests_to_one_host_are_spaced_out(
    web: Web, client: PoliteClient, clock: Clock
) -> None:
    web.page("example.org", "/a")
    web.page("other.org", "/a")

    await client.get("https://example.org/a")
    assert clock.sleeps == [1]  # between robots.txt and the page

    await client.get("https://other.org/a")
    assert clock.sleeps == [1, 1]  # other.org waited only for its own robots.txt


@pytest.mark.parametrize(
    "failure",
    [httpx.Response(429), httpx.Response(503), httpx.ConnectError("x"), httpx.ReadTimeout("x")],
    ids=["429", "503", "connection", "timeout"],
)
async def test_temporary_failures_are_retried_with_growing_waits(
    web: Web, client: PoliteClient, clock: Clock, failure: httpx.Response | Exception
) -> None:
    web.on("api.test", "/v1/search").mock(
        side_effect=[failure, failure, failure, httpx.Response(200, headers=HTML, text="ok")]
    )

    page = await client.get("https://api.test/v1/search", api=API)

    assert page.body == b"ok"
    assert clock.sleeps == [1, 2, 4]


async def test_retries_stop_after_four_attempts(web: Web, client: PoliteClient) -> None:
    route = web.page("api.test", "/v1/search", status_code=500)

    with pytest.raises(FetchError, match="HTTP status 500 after 4 attempts") as error:
        await client.get("https://api.test/v1/search", api=API)

    assert route.call_count == 4
    assert error.value.status == 500


async def test_unknown_host_is_a_clear_error(web: Web, client: PoliteClient) -> None:
    api = ApiAccess(endpoints=("https://missing.test/",))

    for access in (api, None):
        with pytest.raises(FetchError, match=r"missing\.test could not be reached"):
            await client.get("https://missing.test/", api=access)


@pytest.mark.parametrize("as_date", [False, True], ids=["seconds", "date"])
async def test_retry_after_is_honoured(
    web: Web, client: PoliteClient, clock: Clock, as_date: bool
) -> None:
    value = format_datetime(datetime.now(UTC) + timedelta(seconds=30)) if as_date else "30"
    web.on("api.test", "/v1/search").mock(
        side_effect=[
            httpx.Response(429, headers={"retry-after": value}),
            httpx.Response(200, headers=HTML),
        ]
    )

    await client.get("https://api.test/v1/search", api=API)

    assert clock.sleeps == [pytest.approx(30, abs=2)]


async def test_a_very_long_retry_after_fails_at_once(
    web: Web, client: PoliteClient, clock: Clock
) -> None:
    web.page("api.test", "/v1/search", status_code=429, headers={"retry-after": "3600"})

    with pytest.raises(FetchError, match="wait 3600 seconds"):
        await client.get("https://api.test/v1/search", api=API)

    assert clock.sleeps == []


# --- Redirects


async def test_each_redirect_hop_follows_robots(web: Web, client: PoliteClient) -> None:
    web.page("example.org", "/a", status_code=301, headers={"location": "https://other.org/b"})
    web.allow("other.org", "User-agent: *\nDisallow: /b")

    with pytest.raises(BlockedError, match=r"robots\.txt of other\.org"):
        await client.get("https://example.org/a")


async def test_redirect_reports_the_final_url(web: Web, client: PoliteClient) -> None:
    web.page("example.org", "/a", status_code=302, headers={"location": "/b"})
    web.page("example.org", "/b")

    assert (await client.get("https://example.org/a")).url == "https://example.org/b"


async def test_endless_redirects_stop(web: Web, client: PoliteClient) -> None:
    web.page("example.org", "/a", status_code=302, headers={"location": "/a"})

    with pytest.raises(FetchError, match="more than 5 times"):
        await client.get("https://example.org/a")


# --- Cache


async def test_cache_answers_without_a_request_or_a_wait(
    web: Web, client: PoliteClient, clock: Clock
) -> None:
    route = web.page("example.org", "/a", headers={**HTML, "cache-control": "no-store"})

    first = await client.get("https://example.org/a")
    waits = len(clock.sleeps)
    second = await client.get("https://example.org/a")

    assert first == second
    assert route.call_count == 1
    assert len(clock.sleeps) == waits


async def test_live_pages_expire_and_captures_do_not(
    web: Web, settings: Settings, clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    live, capture = web.page("example.org", "/live"), web.page("example.org", "/capture")

    async def fetch_both() -> tuple[int, int]:
        async with PoliteClient(settings) as client:
            await client.get("https://example.org/live")
            await client.get("https://example.org/capture", capture=True)
        return live.call_count, capture.call_count

    start = time.time()
    assert await fetch_both() == (1, 1)
    monkeypatch.setattr(time, "time", lambda: start + 23 * 3600)
    assert await fetch_both() == (1, 1)
    monkeypatch.setattr(time, "time", lambda: start + 25 * 3600)
    assert await fetch_both() == (2, 1)
    monkeypatch.setattr(time, "time", lambda: start + 20 * 365 * 24 * 3600)
    assert await fetch_both() == (3, 1)


async def test_errors_are_not_cached(web: Web, client: PoliteClient) -> None:
    web.on("example.org", "/a").mock(
        side_effect=[httpx.Response(404), httpx.Response(200, headers=HTML, text="back")]
    )

    with pytest.raises(FetchError):
        await client.get("https://example.org/a")

    assert (await client.get("https://example.org/a")).body == b"back"


# --- API keys


KEYED = ApiAccess(
    endpoints=("https://api.test/v1/search",),
    secret_params={"api_key": SecretStr("PARAM-SECRET")},
    secret_headers={"x-api-key": SecretStr("HEADER-SECRET")},
)


async def test_keys_are_sent_but_never_written_to_the_cache(
    web: Web, client: PoliteClient, settings: Settings
) -> None:
    route = web.page("api.test", "/v1/search", text="BODY-MARKER")

    page = await client.get("https://api.test/v1/search", params={"q": "URL-MARKER"}, api=KEYED)

    sent = route.calls.last.request
    assert sent.url.params["api_key"] == "PARAM-SECRET"
    assert sent.url.params["q"] == "URL-MARKER"
    assert sent.headers["x-api-key"] == "HEADER-SECRET"
    assert "SECRET" not in page.url
    assert "SECRET" not in repr(KEYED)
    stored = b"".join(p.read_bytes() for p in settings.cache_dir.iterdir() if p.is_file())
    # The markers prove that this search can see what the cache stores.
    assert b"BODY-MARKER" in stored
    assert b"URL-MARKER" in stored
    assert b"SECRET" not in stored


async def test_keys_do_not_follow_redirects(
    web: Web, client: PoliteClient, settings: Settings
) -> None:
    location = "https://other.org/x?api_key=PARAM-SECRET&q=1"
    web.page("api.test", "/v1/search", status_code=302, headers={"location": location})
    route = web.page("other.org", "/x")

    page = await client.get("https://api.test/v1/search", api=KEYED)

    sent = route.calls.last.request
    assert "x-api-key" not in sent.headers
    assert page.url == "https://other.org/x?q=1"
    stored = b"".join(p.read_bytes() for p in settings.cache_dir.iterdir() if p.is_file())
    assert b"SECRET" not in stored


async def test_keys_do_not_follow_a_redirect_to_another_endpoint(
    web: Web, client: PoliteClient
) -> None:
    api = KEYED.model_copy(update={"endpoints": (*KEYED.endpoints, "https://mirror.test/v1")})
    location = {"location": "https://mirror.test/v1"}
    web.page("api.test", "/v1/search", status_code=302, headers=location)
    route = web.page("mirror.test", "/v1")

    await client.get("https://api.test/v1/search", api=api)

    sent = route.calls.last.request
    assert "x-api-key" not in sent.headers
    assert "api_key" not in sent.url.params


@pytest.mark.parametrize("status", [401, 500])
async def test_errors_do_not_show_keys(web: Web, client: PoliteClient, status: int) -> None:
    web.page("api.test", "/v1/search", status_code=status)

    with pytest.raises(FetchError) as error:
        await client.get("https://api.test/v1/search", api=KEYED)

    chain = [error.value, error.value.__cause__, error.value.__context__]
    assert "SECRET" not in repr(chain)


# --- Size and type


@pytest.fixture
def small_limit(settings: Settings) -> Settings:
    return settings.model_copy(update={"max_body_bytes": 1000})


@pytest.mark.parametrize("compressed", [False, True], ids=["plain", "compressed"])
async def test_oversized_files_are_refused(
    web: Web, clock: Clock, small_limit: Settings, compressed: bool
) -> None:
    body = b"a" * 100_000
    headers = {**HTML, "content-encoding": "gzip"} if compressed else HTML
    content = gzip.compress(body) if compressed else body
    assert not compressed or len(content) < 1000
    web.page("example.org", "/big", content=content, headers=headers)

    async with PoliteClient(small_limit) as client:
        with pytest.raises(FetchError, match="larger than 1,000 bytes"):
            await client.get("https://example.org/big")


async def test_compressed_pages_are_readable_from_the_network_and_the_cache(
    web: Web, client: PoliteClient
) -> None:
    headers = {**HTML, "content-encoding": "gzip"}
    web.page("example.org", "/a", content=gzip.compress(b"readable"), headers=headers)

    for _ in range(2):
        assert (await client.get("https://example.org/a")).body == b"readable"


@pytest.mark.parametrize(
    ("headers", "described"),
    [({"content-type": "application/zip"}, "application/zip"), ({}, "unknown type")],
)
async def test_unreadable_types_are_refused(
    web: Web, client: PoliteClient, headers: dict[str, str], described: str
) -> None:
    web.page("example.org", "/file", content=b"PK", headers=headers)

    with pytest.raises(FetchError, match=described):
        await client.get("https://example.org/file")
