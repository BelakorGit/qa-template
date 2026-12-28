"""The lines of `qakit config show`: every effective value, masked, with its source (blueprint section 7)."""

from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import cast

from pydantic import BaseModel, HttpUrl

from qakit.config import SecretRef, load_with_layers, origins
from qakit.observability.redaction import MASK, redact


def value_lines(project: Path) -> list[str]:
    """One line per value of the project's settings. Raises ConfigError if they don't load."""
    settings, layers = load_with_layers(project)
    values = _plain(settings)
    masked = redact(values)  # as a whole, so that a sensitive name hides everything below it, as in the logs
    found = origins(layers, list(_leaf_paths(values)))
    return [f"{'.'.join(path)} = {_masked_at(masked, path)}  [{origin}]" for path, origin in found.items()]


def _plain(value: object) -> object:
    """The model's own values in nested dicts. Not model_dump(), which turns a SecretRef into plain text."""
    match value:
        case SecretRef():  # a model too, but one that redact knows
            return value
        case BaseModel():
            return {name: _plain(getattr(value, name)) for name in type(value).model_fields}
        case Mapping():
            return {str(key): _plain(item) for key, item in cast("Mapping[object, object]", value).items()}
        case HttpUrl():
            return str(value)  # redact would print its repr()
        case _:
            return value


def _leaf_paths(value: object, path: tuple[str, ...] = ()) -> Iterator[tuple[str, ...]]:
    if isinstance(value, dict) and value:
        for key, item in cast("dict[str, object]", value).items():
            yield from _leaf_paths(item, (*path, key))
    else:
        yield path


def _masked_at(masked: object, path: tuple[str, ...]) -> object:
    for part in path:
        if not isinstance(masked, dict):
            break  # masked as a whole, above this value
        # redact masks keys too, so one it changed isn't found, and its value stays hidden.
        masked = cast("dict[str, object]", masked).get(part, MASK)
    return masked
