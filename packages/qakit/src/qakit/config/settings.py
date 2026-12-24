"""The typed settings of a run, built from layered sources (blueprint section 7)."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, HttpUrl, ValidationError, field_validator
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    SettingsError,
    TomlConfigSettingsSource,
)

from .secrets import SecretRef
from .sources import plugin_secret_sources, selected_env

ENV_PREFIX = "QAKIT__"
ENV_DELIMITER = "__"
DEFAULT_ENV = "local"


class ConfigError(Exception):
    """Settings are missing or invalid. The message names each variable to set and never quotes a value."""


class AppEndpoints(BaseModel):
    """The addresses of one application under test."""

    model_config = ConfigDict(hide_input_in_errors=True)

    base_url: HttpUrl
    api_url: HttpUrl
    openapi_url: HttpUrl | None = None

    @field_validator("base_url", "api_url", "openapi_url")
    @classmethod
    def _refuse_credentials(cls, url: HttpUrl | None) -> HttpUrl | None:
        if url is not None and (url.username or url.password):
            raise ValueError("a URL can't hold a user name or password; use an account with a secret:// password")
        return url


class Account(BaseModel):
    """A test account, its password given as a reference."""

    model_config = ConfigDict(hide_input_in_errors=True)

    username: str
    password: SecretRef


class Settings(BaseSettings):
    """Everything environment-specific about a run. Build it with `load_settings`."""

    model_config = SettingsConfigDict(
        env_prefix=ENV_PREFIX,
        env_nested_delimiter=ENV_DELIMITER,
        env_file=".env",
        extra="ignore",
        hide_input_in_errors=True,
    )

    env: Literal["local", "dev", "staging", "prod"] = DEFAULT_ENV
    apps: dict[str, AppEndpoints]
    accounts: dict[str, Account] = {}
    allow_destructive: bool = False
    allow_load: bool = False
    allow_dast: bool = False

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """The section 7 order: the first source has the highest priority."""
        explicit = (init_settings, env_settings, dotenv_settings)
        chosen = selected_env(*explicit)
        files = ["config/base.toml", f"config/envs/{chosen or DEFAULT_ENV}.toml"]
        toml = TomlConfigSettingsSource(settings_cls, toml_file=files, deep_merge=True)
        lower = (*plugin_secret_sources(settings_cls), toml)
        if chosen is None and selected_env(*lower) not in (None, DEFAULT_ENV):
            # These sources are read after the file is picked, so the run would get another environment's flags.
            raise ConfigError(
                f"{_variable('env')}: set it here, in .env or as an option, not in TOML or a secret store"
            )
        return (*explicit, *lower)


def load_settings(**overrides: Any) -> Settings:
    """Build the settings; `overrides` are the command-line options and beat every other source.

    Raises ConfigError with one line per problem, each starting with the variable to set.
    """
    try:
        return Settings(**overrides)
    except ValidationError as error:
        problems = [
            f"{_variable(*problem['loc'])}: {problem['msg']}"
            for problem in error.errors(include_url=False, include_context=False, include_input=False)
        ]
    except SettingsError as error:
        # The library names the field only in its message: error parsing value for field "apps" from source ...
        fields = [name for name in Settings.model_fields if f'field "{name}"' in str(error)]
        problems = [f"{_variable(*fields)}: not valid JSON"]
    # Raised out here so that the library's error, which can hold the raw value, isn't kept as __context__.
    raise ConfigError("\n".join(problems))


def _variable(*loc: int | str) -> str:
    return ENV_PREFIX + ENV_DELIMITER.join(str(part) for part in loc).upper()
