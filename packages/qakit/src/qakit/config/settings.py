"""The typed settings of a run, built from layered sources (blueprint section 7)."""

import json
import tomllib
from collections.abc import Collection, Mapping
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, NamedTuple, cast

from pydantic import BaseModel, ConfigDict, HttpUrl, ValidationError, field_validator
from pydantic_settings import (
    BaseSettings,
    DotEnvSettingsSource,
    EnvSettingsSource,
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

_ABSENT = object()


class ConfigError(Exception):
    """Settings are missing or invalid.

    The message names each variable to set, or file or secret store to fix, and quotes no value.
    """


class Layer(NamedTuple):
    """One source of the settings, with the name `qakit config show` gives it."""

    label: str
    source: PydanticBaseSettingsSource


@dataclass
class _Load:
    """One load in progress: the folder its files are in, and the layers it read, highest priority first."""

    project: Path = Path()
    layers: tuple[Layer, ...] = ()


# pydantic-settings calls settings_customise_sources itself, with fixed arguments, so the folder goes in and the layers
# come out this way. Unset, as in a direct Settings() call, the project is the working directory.
_current_load: ContextVar[_Load | None] = ContextVar("qakit_settings_load", default=None)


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
        load = _current_load.get() or _Load()
        load.layers = _layers(settings_cls, load.project, init_settings, env_settings, dotenv_settings)
        return tuple(layer.source for layer in load.layers)


def load_settings(project: Path = Path(), /, **overrides: Any) -> Settings:
    """Build the settings of the project folder; `overrides` are the command-line options and beat every other source.

    Raises ConfigError with one line per problem, each starting with the variable to set, or the file or secret store to
    fix.
    """
    return load_with_layers(project, **overrides)[0]


def load_with_layers(project: Path = Path(), /, **overrides: Any) -> tuple[Settings, tuple[Layer, ...]]:
    """Like `load_settings`, and also returns the layers the settings were read from, for `origins`."""
    load = _Load(project)
    token = _current_load.set(load)
    try:
        # In a dict, since pyright doesn't see pydantic-settings' own arguments on a subclass.
        return Settings(**{"_env_file": project / ".env"}, **overrides), load.layers
    except ValidationError as error:
        problems = [
            f"{_variable(*problem['loc'])}: {problem['msg']}"
            for problem in error.errors(include_url=False, include_context=False, include_input=False)
        ]
    except SettingsError as error:
        # The library names the field only in its message: error parsing value for field "apps" from source ...
        fields = [name for name in Settings.model_fields if f'field "{name}"' in str(error)]
        problems = [f"{_variable(*fields)}: not valid JSON"]
    except UnicodeDecodeError:  # only .env is left: _toml_source reports the TOML files
        problems = [".env: not UTF-8 text"]
    finally:
        _current_load.reset(token)
    # Raised out here so that the library's error, which can hold the raw value, isn't kept as __context__.
    raise ConfigError("\n".join(problems))


def origins(layers: Collection[Layer], paths: Collection[tuple[str, ...]]) -> dict[tuple[str, ...], str]:
    """Where the value at each path came from: the label of the highest layer that has it, or `default`.

    For a value from the environment or .env the label is followed by the variables that hold it.
    """
    supplied = [(layer, layer.source()) for layer in layers]
    return {path: _origin(supplied, path) for path in paths}


def _origin(supplied: list[tuple[Layer, dict[str, Any]]], path: tuple[str, ...]) -> str:
    for layer, values in supplied:
        kept = _value_at(values, path)
        if kept is not _ABSENT:
            variables = _variables_holding(layer.source, path, kept)
            return f"{layer.label}: {', '.join(variables)}" if variables else layer.label
    return "default"


def _variables_holding(source: PydanticBaseSettingsSource, path: tuple[str, ...], kept: object) -> list[str]:
    """The variables that cover `path` and whose own value is the one the source kept.

    Two can set the same path, one directly and one inside its JSON, and their order decides which value is kept.
    """
    if type(source) not in (EnvSettingsSource, DotEnvSettingsSource):  # the cloud stores have subclasses of the first
        return []
    env_vars = cast("EnvSettingsSource", source).env_vars
    found: list[str] = []
    for length in range(len(path), 0, -1):
        name = _variable(*path[:length])
        text = env_vars.get(name.lower())
        if text is None:
            continue
        rest = path[length:]
        if (not rest and text == kept) or _value_at(_from_json(text), rest) == kept:
            found.append(name)
    return found


def _from_json(text: str) -> object:
    try:
        return json.loads(text)
    except ValueError:
        return _ABSENT


def _value_at(values: object, path: tuple[str, ...]) -> object:
    for part in path:
        if not isinstance(values, Mapping) or part not in values:
            return _ABSENT
        values = cast("Mapping[str, object]", values)[part]
    return values


def _layers(
    settings_cls: type[BaseSettings],
    project: Path,
    options: PydanticBaseSettingsSource,
    environment: PydanticBaseSettingsSource,
    dotenv: PydanticBaseSettingsSource,
) -> tuple[Layer, ...]:
    """The one list of sources: the settings are read from it, and `qakit config show` explains them with it."""
    explicit = (Layer("option", options), Layer("environment", environment), Layer(".env", dotenv))
    chosen = selected_env(*(layer.source for layer in explicit))
    files = (f"config/envs/{chosen or DEFAULT_ENV}.toml", "config/base.toml")
    lower = (
        *(Layer(f"secret store {type(source).__name__}", source) for source in plugin_secret_sources(settings_cls)),
        *(Layer(name, _toml_source(settings_cls, project, name)) for name in files),
    )
    # These sources are read after the environment's file is picked, so `env` in one of them contradicts that choice or
    # does nothing. It is refused whatever it says (section 7).
    misplaced = [layer.label for layer in lower if selected_env(layer.source) is not None]
    if misplaced:
        advice = f"env can't be set here; use {_variable('env')}, in the environment or .env, or an option"
        raise ConfigError("\n".join(f"{label}: {advice}" for label in misplaced))
    return (*explicit, *lower)


def _toml_source(settings_cls: type[BaseSettings], project: Path, name: str) -> TomlConfigSettingsSource:
    try:
        return TomlConfigSettingsSource(settings_cls, toml_file=project / name)
    except tomllib.TOMLDecodeError as error:
        problem = f"not valid TOML: {error}"
    except UnicodeDecodeError:
        problem = "not UTF-8 text"
    # Raised out here so that the library's error, which holds the file's text, isn't kept as __context__.
    raise ConfigError(f"{name}: {problem}")


def _variable(*loc: int | str) -> str:
    return ENV_PREFIX + ENV_DELIMITER.join(str(part) for part in loc).upper()
