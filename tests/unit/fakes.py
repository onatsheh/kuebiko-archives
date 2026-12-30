"""A fake internet and a fake clock, so that tests never use the network or wait."""

import socket
from pathlib import Path
from typing import Any

import httpx
import respx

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


FIXTURES = Path(__file__).parent.parent / "fixtures"


def recorded(name: str) -> dict[str, Any]:
    """The arguments for ``Web.page`` that replay a recorded answer."""
    kind = "application/atom+xml" if name.endswith(".xml") else "application/json"
    return {"content": (FIXTURES / name).read_bytes(), "headers": {"content-type": kind}}


def sent(route: respx.Route) -> dict[str, str]:
    """The query parameters of the last request."""
    return dict(route.calls.last.request.url.params)
