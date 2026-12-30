from pathlib import Path

import pytest

from kuebiko.config import Settings, load_settings
from kuebiko.errors import ConfigError


@pytest.fixture
def config_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "config.toml"
    monkeypatch.setitem(Settings.model_config, "toml_file", path)
    return path


def test_defaults_without_a_config_file(config_file: Path) -> None:
    settings = load_settings()

    assert settings.contact_email is None
    assert settings.library_path == Path.home() / ".kuebiko" / "library.db"
    assert settings.requests_per_second == 1
    assert settings.max_body_bytes == 25_000_000
    assert settings.cache_hours == 24


def test_environment_overrides_the_file(config_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config_file.write_text('contact_email = "file@example.org"\ncache_hours = 2\n')
    monkeypatch.setenv("KUEBIKO_CONTACT_EMAIL", "env@example.org")

    settings = load_settings()

    assert settings.contact_email == "env@example.org"
    assert settings.cache_hours == 2


def test_home_shortcut_is_expanded(config_file: Path) -> None:
    config_file.write_text('library_path = "~/research.db"\n')

    assert load_settings().library_path == Path.home() / "research.db"


@pytest.mark.parametrize(
    ("content", "setting"),
    [
        ("requests_per_second = 0\n", "requests_per_second"),
        ('contact_email = "not an email"\n', "contact_email"),
        ("cache_huors = 2\n", "cache_huors"),
    ],
)
def test_bad_value_names_the_setting(config_file: Path, content: str, setting: str) -> None:
    config_file.write_text(content)

    with pytest.raises(ConfigError, match=setting):
        load_settings()


def test_broken_toml_names_the_file(config_file: Path) -> None:
    config_file.write_text("contact_email = \n")

    with pytest.raises(ConfigError, match=r"config\.toml"):
        load_settings()
