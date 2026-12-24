"""Where settings come from, besides the sources pydantic-settings passes in (blueprint section 7)."""

from pydantic_settings import BaseSettings, PydanticBaseSettingsSource


def plugin_secret_sources(settings_cls: type[BaseSettings]) -> tuple[PydanticBaseSettingsSource, ...]:
    """The secret stores of the installed cloud plugins, ranked between `.env` and the TOML files.

    Empty until the plugin registry exists to fill it.
    """
    return ()


def selected_env(*sources: PydanticBaseSettingsSource) -> str | None:
    """The environment named by the first source that sets `env`, or None."""
    for source in sources:
        values = source()
        if "env" in values:
            return str(values["env"])
    return None
