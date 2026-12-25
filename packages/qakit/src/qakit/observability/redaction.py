"""Masks secrets and auth headers in anything about to be shown (blueprint sections 7 and 20)."""

import re
from collections.abc import Collection, Mapping
from typing import cast

from pydantic import SecretStr

from qakit.config import SecretRef

MASK = "***"

# Names whose values are secret. The first group may stand anywhere in a name, the second only at its end.
_ANYWHERE = r"api[-_]?key|secret|credential|private[-_]?key"
_AT_THE_END = r"authorization|cookies?|passwords?|token"

_SENSITIVE_NAME = re.compile(rf"{_ANYWHERE}|(?:{_AT_THE_END})\Z", re.IGNORECASE)

# The same names in free text, then a separator: `name: x`, `name=x`, `"name": "x"`, `\"name\": \"x\"` or the
# printed pair `('name', 'x')`. Everything after it on the line goes, since where the value ends is a guess.
# After a pair's comma that may be the next line: indented HAR text has `"name": "Cookie",` and then the value.
# The {0,64} keeps the search linear: with * a long run of such names takes quadratic time.
_SENSITIVE_TEXT = re.compile(
    rf"((?:(?:{_ANYWHERE})[\w-]{{0,64}}|{_AT_THE_END})(?:\\*[\"']?\s*[:=][ \t]*|\\*[\"']\s*,\s*)).+",
    re.IGNORECASE,
)


def redact(value: object) -> object:
    """A copy of `value`, safe to print: secrets, and the values under sensitive names, become `***`.

    Containers are copied and masked inside. An object of any other type becomes its masked repr(), so that
    nothing downstream can print a part of it that was never checked.

    Text is masked line by line: after a sensitive name, the rest of that line becomes `***`. In indented JSON or
    HAR text the records below a line such as `"cookies": [` stay readable, so parse such content and pass the
    parsed data instead.
    """
    match value:
        case None | bool() | int() | float():
            return value
        case SecretStr() | SecretRef():
            return MASK
        case str():
            return _SENSITIVE_TEXT.sub(rf"\1{MASK}", value)
        case Mapping():
            return redact_mapping(cast("Mapping[object, object]", value))
        case list() | tuple() | set() | frozenset():
            return _redact_items(cast("Collection[object]", value))
        case _:
            return redact(_decoded(value) if isinstance(value, bytes) else repr(value))


def redact_mapping(mapping: Mapping[object, object]) -> dict[str, object]:
    """A masked copy of `mapping`, its keys as text."""
    # {"name": "Cookie", "value": "x"} is a header too: HAR files and Playwright's headers_array() use it.
    record_name = next((item for key, item in mapping.items() if _name_text(key).lower() == "name"), None)
    return {
        str(redact(key)): _redact_named(record_name if _name_text(key).lower() == "value" else key, item)
        for key, item in mapping.items()
    }


def _redact_items(container: Collection[object]) -> object:
    match list(container):
        case [str() | bytes() as name, value]:  # may be a header written as a (name, value) pair
            items = [redact(name), _redact_named(name, value)]
        case others:
            items = [redact(item) for item in others]
    return tuple(items) if isinstance(container, tuple) else items


def _redact_named(name: object, value: object) -> object:
    return MASK if _SENSITIVE_NAME.search(_name_text(name)) else redact(value)


def _name_text(name: object) -> str:
    """The text of a name, or nothing if it is neither str nor bytes."""
    if isinstance(name, bytes):
        return _decoded(name)
    return name if isinstance(name, str) else ""


def _decoded(value: bytes) -> str:
    return value.decode(errors="backslashreplace")
