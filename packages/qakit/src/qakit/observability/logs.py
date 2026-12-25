"""structlog set up for a run: JSON in CI, readable lines locally (blueprint section 15)."""

import sys
from contextlib import AbstractContextManager

import structlog
from structlog.contextvars import bound_contextvars, merge_contextvars
from structlog.dev import ConsoleRenderer, plain_traceback
from structlog.processors import JSONRenderer, TimeStamper, add_log_level, format_exc_info
from structlog.typing import EventDict, FilteringBoundLogger, Processor, WrappedLogger

from .redaction import redact_mapping
from .standard import mask_standard_logging

_CONTEXT_KEYS = ("run_id", "worker", "test_id", "correlation_id")


def configure_logging(*, run_id: str, worker: str, ci: bool) -> None:
    """Set up logging for this process: JSON lines if `ci`, else readable ones.

    Records of the standard `logging` module keep their own format, but are masked from now on too.
    """
    _configure(run_id=run_id, worker=worker, ci=ci)
    mask_standard_logging()


def get_logger() -> FilteringBoundLogger:
    """A logger whose lines carry the run context and are masked, even before `configure_logging`.

    A logger kept from before `configure_logging` follows the new setup, but one made from it with `.bind()`
    keeps the old one, without a run ID. So don't call `.bind()` at import time.
    """
    if not structlog.is_configured():
        # structlog's own defaults mask nothing and print local variables in tracebacks.
        _configure(run_id=None, worker=None, ci=False)
    return structlog.get_logger()


def log_context(*, test_id: str, correlation_id: str) -> AbstractContextManager[None]:
    """Name the test and its correlation ID on every line logged inside the `with` block."""
    return bound_contextvars(test_id=test_id, correlation_id=correlation_id)


def _configure(*, run_id: str | None, worker: str | None, ci: bool) -> None:
    def add_run_context(_logger: WrappedLogger, _method: str, event_dict: EventDict) -> EventDict:
        run = {"run_id": run_id, "worker": worker}
        for key in _CONTEXT_KEYS:
            # Taken out and put back, so that the four always end the line in this order.
            event_dict[key] = event_dict.pop(key, run.get(key))
        return event_dict

    renderer: Processor
    if ci:
        timestamp, renderer = TimeStamper(fmt="iso", utc=True), JSONRenderer()
    else:
        timestamp = TimeStamper(fmt="%H:%M:%S", utc=False)
        renderer = ConsoleRenderer(
            colors=sys.platform != "win32" and sys.stdout.isatty(),  # on Windows colours need colorama
            sort_keys=False,
            exception_formatter=plain_traceback,  # the default prints local variables when rich is installed
        )
    structlog.configure(
        processors=[
            merge_contextvars,
            add_run_context,
            add_log_level,
            timestamp,
            format_exc_info,
            _redact_event,  # last before the renderer, so that it sees the traceback too
            renderer,
        ],
        logger_factory=structlog.PrintLoggerFactory(),
    )


def _redact_event(_logger: WrappedLogger, _method: str, event_dict: EventDict) -> EventDict:
    # An ID such as test_keys.py::TestApiKey::test_a is no secret, but the rule for free text would cut it.
    context = {key: event_dict[key] for key in _CONTEXT_KEYS if isinstance(event_dict[key], str)}
    return {**redact_mapping({**event_dict}), **context}
