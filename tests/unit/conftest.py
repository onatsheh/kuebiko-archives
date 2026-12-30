import os
import socket
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
import respx
import structlog
from fakes import Clock, Web

from kuebiko.config import Settings
from kuebiko.http import PoliteClient


@pytest.fixture(autouse=True)
def config_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Keep the developer's own settings out of every test."""
    for name in os.environ:
        if name.startswith("KUEBIKO_"):
            monkeypatch.delenv(name)
    path = tmp_path / "config.toml"
    monkeypatch.setitem(Settings.model_config, "toml_file", path)
    return path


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


@pytest.fixture(autouse=True)
def fresh_logging() -> Iterator[None]:
    """A command points the logger at its own stderr, which is closed when the command ends."""
    yield
    structlog.reset_defaults()
