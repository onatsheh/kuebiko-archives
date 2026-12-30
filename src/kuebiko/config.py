"""User settings from ~/.kuebiko/config.toml and KUEBIKO_* environment variables."""

import re
from pathlib import Path
from tomllib import TOMLDecodeError
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, Field, HttpUrl, SecretStr, ValidationError
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    TomlConfigSettingsSource,
)

from kuebiko.errors import ConfigError

HOME = Path.home() / ".kuebiko"

LANGUAGE_CODES_URL = "https://en.wikipedia.org/wiki/List_of_Wikipedias"

UserPath = Annotated[Path, AfterValidator(Path.expanduser)]


def _language_code(code: str) -> str:
    # The code becomes part of a host name, so nothing that could change the host may pass.
    if not re.fullmatch(r"[a-z]{2,}(-[a-z]+)*", code.lower()):
        raise ValueError(
            f"{code!r} is not a Wikipedia language code such as en or zh-yue. "
            f"See {LANGUAGE_CODES_URL}"
        )
    return code.lower()


LanguageCode = Annotated[str, AfterValidator(_language_code)]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="KUEBIKO_",
        env_nested_delimiter="__",
        toml_file=HOME / "config.toml",
        extra="forbid",
        frozen=True,
    )

    contact_email: str | None = Field(default=None, pattern=r"^[^@\s]+@[^@\s]+$")
    library_path: UserPath = HOME / "library.db"
    cache_dir: UserPath = HOME / "cache"
    requests_per_second: float = Field(default=1, gt=0)
    max_body_bytes: int = Field(default=25_000_000, gt=0)
    cache_hours: float = Field(default=24, gt=0)
    log_level: Literal["debug", "info", "warning", "error"] = "warning"
    api_keys: dict[str, SecretStr] = {}
    searxng_url: HttpUrl | None = None
    wikipedia_langs: tuple[LanguageCode, ...] = Field(default=("en",), min_length=1)

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return init_settings, env_settings, TomlConfigSettingsSource(settings_cls)


def load_settings(**overrides: Any) -> Settings:
    """Read the settings, turning every mistake into one readable error.

    An override replaces its setting, unless it is None.
    """
    path = Settings.model_config.get("toml_file")
    try:
        return Settings(**{k: v for k, v in overrides.items() if v is not None})
    except TOMLDecodeError as error:
        raise ConfigError(f"{path} is not valid TOML: {error}. Fix or delete the file.") from error
    except ValidationError as error:
        # Leave the rejected values out: a setting may hold a secret.
        problems = "\n".join(
            f"  {'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors()
        )
        raise ConfigError(
            f"Some settings are not valid:\n{problems}\n"
            f"Fix them in {path} or in the matching KUEBIKO_ environment variables."
        ) from None
