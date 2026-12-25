"""The masking of `redact` for records of the standard `logging` module, which third-party libraries use."""

import logging
from collections.abc import Callable, Mapping
from typing import Any

from .redaction import MASK, redact


class _MaskedRecords:
    """A log record factory that masks what the previous factory made, before any handler sees it."""

    def __init__(self, previous: Callable[..., logging.LogRecord]) -> None:
        self._previous = previous

    def __call__(self, *args: Any, **kwargs: Any) -> logging.LogRecord:
        record = self._previous(*args, **kwargs)
        try:
            _mask(record)
        except Exception:  # a message whose str() raises, say; masking must never break the code that logs
            record.msg, record.args = "(a log message that could not be masked)", ()
            record.exc_info = record.exc_text = record.stack_info = None
        return record


def mask_standard_logging() -> None:
    """Mask every standard log record of this process from now on. Calling it again changes nothing.

    Not masked: values passed with `extra=`, which are added to a record later, and the exception in `exc_info`.
    Only its printed traceback, `exc_text`, is masked, so a handler that renders `exc_info` itself shows it as it is.
    """
    factory = logging.getLogRecordFactory()
    if not isinstance(factory, _MaskedRecords):
        logging.setLogRecordFactory(_MaskedRecords(factory))


def _mask(record: logging.LogRecord) -> None:
    try:
        message = record.getMessage()
    except Exception:  # a bad format string, or an argument that can't be printed
        _mask_unformatted(record)
    else:
        masked = redact(message)
        if masked != message:
            record.msg, record.args = masked, ()
    if record.exc_info:
        # Formatters print exc_text, when it is set, instead of formatting the exception again.
        record.exc_text = str(redact(logging.Formatter().formatException(record.exc_info)))
    if record.stack_info:
        record.stack_info = str(redact(record.stack_info))


def _mask_unformatted(record: logging.LogRecord) -> None:
    """Mask every argument in place, since any of them may be a secret, or the name of one.

    With a bad format string the record stays bad, so logging still reports the call, arguments included.
    """
    text = str(record.msg)
    args = _masked_in_place(record.args)
    if _fits(text, args):  # the format string is good: an argument couldn't be printed
        record.msg, record.args = redact(text % args), ()
        return
    message = str(redact(text))
    if _fits(message, args):
        message += " %d"  # masking took the bad placeholder out, and this one can't be filled either
    record.msg, record.args = message, args


def _masked_in_place(args: tuple[object, ...] | Mapping[str, object] | None) -> tuple[str, ...] | dict[str, object]:
    if isinstance(args, Mapping):
        return dict.fromkeys(args, MASK)
    return (MASK,) * len(args or ())


def _fits(text: str, args: tuple[str, ...] | dict[str, object]) -> bool:
    """Whether `text` can be formatted with `args`."""
    try:
        _ = text % args
    except Exception:
        return False
    return True
