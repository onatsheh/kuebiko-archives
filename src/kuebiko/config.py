"""User settings from ~/.kuebiko/config.toml and KUEBIKO_* environment variables."""

from pathlib import Path
from tomllib import TOMLDecodeError
from typing import Annotated

from pydantic import AfterValidator, Field, ValidationError
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    TomlConfigSettingsSource,
)

from kuebiko.errors import ConfigError

HOME = Path.home() / ".kuebiko"

UserPath = Annotated[Path, AfterValidator(Path.expanduser)]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="KUEBIKO_", toml_file=HOME / "config.toml", extra="forbid", frozen=True
    )

    contact_email: str | None = Field(default=None, pattern=r"^[^@\s]+@[^@\s]+$")
    library_path: UserPath = HOME / "library.db"
    cache_dir: UserPath = HOME / "cache"
    requests_per_second: float = Field(default=1, gt=0)
    max_body_bytes: int = Field(default=25_000_000, gt=0)
    cache_hours: float = Field(default=24, gt=0)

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


def load_settings() -> Settings:
    """Read the settings, turning every mistake into one readable error."""
    path = Settings.model_config.get("toml_file")
    try:
        return Settings()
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
