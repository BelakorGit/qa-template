"""The `@step` decorator: an Allure step plus a log line with its duration (blueprint sections 8 and 15)."""

import inspect
import re
import string
from collections.abc import Callable, Mapping, Sequence
from functools import wraps
from time import perf_counter
from typing import Any

import allure

from qakit.observability import get_logger, redact
from qakit.observability.redaction import MASK


def step[**P, R](title: str) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """Report each call of the decorated function as a step, such as `@step("Sign in as {email}")`.

    The title may name any argument of the function, its attributes and a format: `{user.email}`, `{amount:.2f}`.
    Secrets in it show as `***`, but one passed as plain text under a harmless name can't be recognised. No other
    argument is reported.

    Async functions and generators are refused with a TypeError: their step would end before their work does.
    """

    def decorate(function: Callable[P, R]) -> Callable[P, R]:
        if (
            inspect.iscoroutinefunction(function)
            or inspect.isgeneratorfunction(function)
            or inspect.isasyncgenfunction(function)
        ):
            raise TypeError(
                f"@step can't decorate {function.__qualname__}: the step of an async function or a generator "
                "would end before its work does"
            )
        signature = inspect.signature(function)

        @wraps(function)
        def reported(*args: P.args, **kwargs: P.kwargs) -> R:
            __tracebackhide__ = True  # pytest then shows the failing line, not this wrapper
            arguments = signature.bind(*args, **kwargs)
            arguments.apply_defaults()
            shown = str(redact(_Title().vformat(title, (), arguments.arguments)))
            outcome: dict[str, str] = {}
            start = perf_counter()
            try:
                with allure.step(shown):
                    return function(*args, **kwargs)
            except BaseException as error:  # pytest's own skip and fail are no Exception
                outcome["error"] = type(error).__name__
                raise
            finally:
                duration_ms = round((perf_counter() - start) * 1000, 1)
                get_logger().info("step", title=shown, duration_ms=duration_ms, **outcome)

        return reported

    return decorate


class _Title(string.Formatter):
    """Fills in a title, with `***` for a placeholder that is secret by its name or its type."""

    def get_field(self, field_name: str, args: Sequence[Any], kwargs: Mapping[str, Any]) -> Any:
        value, key = super().get_field(field_name, args, kwargs)
        # Any part may be the sensitive one: `{headers[Authorization]}`, `{account.password}`, `{token.value}`.
        parts = re.split(r"[.\[\]]+", field_name)
        return (_Hidden() if any(redact({part: value}) == {part: MASK} for part in parts) else value), key


class _Hidden:
    """Prints as `***`, whatever format the title asks for."""

    def __repr__(self) -> str:
        return MASK

    def __format__(self, spec: str) -> str:
        return MASK
