from pathlib import Path

import pytest

from kuebiko.config import load_settings
from kuebiko.errors import ConfigError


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


def test_api_keys_come_from_the_file_or_the_environment(
    config_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config_file.write_text('[api_keys]\nopenalex = "from-file"\nother = "kept"\n')
    monkeypatch.setenv("KUEBIKO_API_KEYS__OPENALEX", "from-env")

    settings = load_settings()

    keys = {name: key.get_secret_value() for name, key in settings.api_keys.items()}
    assert keys == {"openalex": "from-env", "other": "kept"}
    assert "from-env" not in repr(settings)


def test_wikipedia_languages_default_to_english() -> None:
    assert load_settings().wikipedia_langs == ("en",)


def test_an_override_replaces_the_setting(config_file: Path) -> None:
    config_file.write_text('wikipedia_langs = ["en", "ja"]\n')

    assert load_settings().wikipedia_langs == ("en", "ja")
    assert load_settings(wikipedia_langs=["ZH-Yue"]).wikipedia_langs == ("zh-yue",)
    assert load_settings(wikipedia_langs=None).wikipedia_langs == ("en", "ja")


@pytest.mark.parametrize("code", ["evil.com/x", "en.evil", "a@b", "en:80", "en\n", "e", ""])
def test_unsafe_language_codes_are_refused(code: str) -> None:
    with pytest.raises(ConfigError, match="not a Wikipedia language code"):
        load_settings(wikipedia_langs=[code])
