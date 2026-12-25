"""P0-06: the run's log context and masking in the standard logging module (sections 15 and 7).

Each test writes a small project with a copy of the repo's own pyproject.toml and runs pytest in a process of
its own, then reads what was really printed. pytest prints the source of a failing test, so the inner tests
build each secret from parts. Every secret here is made up.
"""

from __future__ import annotations

import json
import os
import re
from itertools import takewhile
from pathlib import Path
from typing import Any

import pytest

pytest_plugins = ["pytester"]

REPO_ROOT = Path(__file__).resolve().parents[2]

SETTINGS = """
[apps.shop]
base_url = "http://localhost:8000"
api_url = "http://localhost:8000/api"
"""

LOGGING_TESTS = """
import pytest

from qakit.observability import get_logger


@pytest.fixture
def around():
    get_logger().info("in setup")
    yield
    get_logger().info("in teardown")


def test_first(around):
    get_logger().info("in call")


def test_second(around):
    get_logger().info("in call")
"""

FIRST = "tests/test_flow.py::test_first"
SECOND = "tests/test_flow.py::test_second"
PHASES = ["in setup", "in call", "in teardown"]

TOKEN = "-".join(["fake", "std", "token"])
STACK_TOKEN = "-".join(["fake", "stack", "token"])

# A library that logs through the standard module, and a test that fails on purpose so that pytest shows
# what was captured. The handler is an ordinary one, as an application or library would attach.
LIBRARY = """
import contextlib
import logging

import pytest

log = logging.getLogger("thirdparty")


def token():
    return "-".join(["fake", "std", "token"])


{send}

def test_sends():
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("PLAIN %(message)s"))
    log.addHandler(handler)
    send()
    pytest.fail("failed on purpose")
"""

SEND_WARNING = """
def send():
    log.warning("POST %s failed, headers %s", "/checkout", {"Authorization": "Bearer " + token()})
"""

SEND_EXCEPTION = """
def send():
    try:
        raise RuntimeError("401 from /checkout, sent Authorization: Bearer " + token())
    except RuntimeError:
        log.exception("sign in failed")
"""

# A stack holds source lines, so this secret is written in one. pytest doesn't print send()'s source.
SEND_STACK = f"""
def send():
    log.warning("slow POST %s", "/checkout", stack_info=True)  # Authorization: Bearer {STACK_TOKEN}
"""

# Three placeholders and two arguments. pytest's own handler raises for that, which the library ignores here.
# No argument of such a broken call is shown, not even "/checkout".
SEND_BROKEN_FORMAT = """
def send():
    with contextlib.suppress(TypeError):
        log.warning("POST %s %s %s", "/checkout", "Authorization: Bearer " + token())
"""

# Broken formats again, with the header's name apart from its value: in the format string (with too many and
# too few arguments), and in an argument of its own.
SEND_SPLIT_BROKEN_FORMATS = """
def send():
    with contextlib.suppress(TypeError):
        log.warning("Authorization: ", "Bearer " + token())
    with contextlib.suppress(TypeError):
        log.warning("Authorization: %s %s", "Bearer " + token())
    with contextlib.suppress(TypeError):
        log.warning("%s: %s %s %s", "Authorization", "Bearer " + token(), "x")
"""

# The header's name in more places, one broken call each, and last a broken call that holds nothing secret.
# Masking the format string must not swallow the "%(v)d" after "Authorization:" and so mend that call.
SEND_OTHER_BROKEN_FORMATS = """
def send():
    with contextlib.suppress(TypeError):
        log.warning("%s %s %s", "Authorization: ", "Bearer " + token())
    with contextlib.suppress(TypeError):
        log.warning("%s: %s %s %s", b"Authorization", "Bearer " + token(), "x")
    with contextlib.suppress(TypeError):
        log.warning("%(h)s: %(v)d", {"h": "Authorization", "v": "Bearer " + token()})
    with contextlib.suppress(TypeError):
        log.warning("Authorization", "Bearer " + token())
    with contextlib.suppress(TypeError):
        log.warning("Authorization: %(v)d", {"v": "Bearer " + token()})
    with contextlib.suppress(TypeError):
        log.warning("POST %s %s", "/checkout")
"""

# Broken calls that nothing suppresses. pytest's traceback shows their arguments, which masking doesn't cover.
BROKEN_CALLS = """
import logging

log = logging.getLogger("thirdparty")


def test_with_a_tuple():
    log.warning("Authorization: %s %s", "Bearer " + "-".join(["fake", "std", "token"]))


def test_with_a_dict():
    log.warning("Authorization: %(v)d", {"v": "Bearer " + "-".join(["fake", "std", "token"])})
"""

UNPRINTABLE = """
import logging

log = logging.getLogger("thirdparty")


class Unprintable:
    def __repr__(self):
        raise ValueError("no repr")


def test_logs_it():
    secret = "-".join(["fake", "std", "token"])
    log.warning("%s sent %s", Unprintable(), "Authorization: Bearer " + secret)
"""


@pytest.fixture
def project(pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch) -> pytest.Pytester:
    """A project with the repo's pytest configuration and one app, free of the outer run's variables."""
    for name in list(os.environ):
        if name.upper().startswith("QAKIT__") or name in ("PYTEST_ADDOPTS", "PYTEST_DISABLE_PLUGIN_AUTOLOAD"):
            monkeypatch.delenv(name)
    pytester.path.joinpath("pyproject.toml").write_text((REPO_ROOT / "pyproject.toml").read_text())
    pytester.makefile(".toml", **{"config/base": SETTINGS})
    return pytester


def section(result: pytest.RunResult, title: str) -> str:
    """The part of pytest's output under the header with this title, up to the next header."""
    header = re.compile(r"[-=]{5,} .+ [-=]{5,}")
    starts = [i for i, line in enumerate(result.outlines) if header.fullmatch(line) and f" {title} " in line]
    assert starts, f"no {title!r} section in:\n{result.stdout.str()}"
    return "\n".join(takewhile(lambda line: not header.fullmatch(line), result.outlines[starts[0] + 1 :]))


def test_every_log_line_of_a_test_carries_its_id_and_its_own_correlation_id(project: pytest.Pytester) -> None:
    """From setup to teardown each JSON line names its test and correlation ID, and the run and worker."""
    project.makepyfile(**{"tests/test_flow": LOGGING_TESTS})

    result = project.runpytest_subprocess("--ci", "-s")

    assert result.ret == pytest.ExitCode.OK, result.stderr.str()
    result.assert_outcomes(passed=2)
    # pytest's progress marks can stand in front of a line, so each JSON object starts at its brace.
    lines: list[dict[str, Any]] = [json.loads(line[line.index("{") :]) for line in result.outlines if "run_id" in line]
    by_test = {test_id: [line for line in lines if line["test_id"] == test_id] for test_id in (FIRST, SECOND)}
    assert len(lines) == 6
    assert [line["event"] for line in by_test[FIRST]] == PHASES
    assert [line["event"] for line in by_test[SECOND]] == PHASES
    [first] = {line["correlation_id"] for line in by_test[FIRST]}
    [second] = {line["correlation_id"] for line in by_test[SECOND]}
    assert first
    assert second
    assert first != second
    [(run_id, worker)] = {(line["run_id"], line["worker"]) for line in lines}
    assert re.fullmatch(r"[0-9a-f]{12}", run_id)
    assert worker == "main"


def test_a_given_run_id_is_used_and_without_ci_the_lines_are_readable(project: pytest.Pytester) -> None:
    """--run-id is on every line, and a run without --ci writes readable lines, not JSON."""
    project.makepyfile(**{"tests/test_flow": LOGGING_TESTS})

    result = project.runpytest_subprocess("--run-id", "nightly-7", "-s")

    assert result.ret == pytest.ExitCode.OK, result.stderr.str()
    result.assert_outcomes(passed=2)
    lines = [line for line in result.outlines if "run_id=" in line]
    assert len(lines) == 6
    for line in lines:
        assert "run_id=nightly-7 worker=main " in line
        assert "{" not in line
    assert sum(f"test_id={FIRST} " in line for line in lines) == 3
    assert sum(f"test_id={SECOND} " in line for line in lines) == 3


@pytest.mark.parametrize(
    ("send", "secret", "kept"),
    [
        pytest.param(SEND_WARNING, TOKEN, ["POST /checkout failed"], id="warning"),
        pytest.param(SEND_EXCEPTION, TOKEN, ["sign in failed", "RuntimeError: 401 from /checkout"], id="exception"),
        pytest.param(SEND_STACK, STACK_TOKEN, ["slow POST /checkout", "Stack (most recent call last)"], id="stack"),
    ],
)
def test_a_standard_library_log_record_is_masked(
    project: pytest.Pytester, send: str, secret: str, kept: list[str]
) -> None:
    """An Authorization header is masked in live output, in a plain handler's output and in the captured log."""
    project.makepyfile(**{"tests/test_library": LIBRARY.format(send=send)})

    result = project.runpytest_subprocess("-o", "log_cli=true")

    result.assert_outcomes(failed=1)
    for title in ("live log call", "Captured stderr call", "Captured log call"):
        shown = section(result, title)
        for text in [*kept, "***"]:
            assert text in shown, title
        assert secret not in shown, title
    assert secret not in result.stdout.str() + result.stderr.str()


def test_the_arguments_of_a_broken_format_string_are_masked(project: pytest.Pytester) -> None:
    """When logging reports a bad format string, every argument it prints is ***, harmless or not.

    That includes calls where the header's name stands in the format string or in another argument than its value.
    """
    project.makepyfile(**{"tests/test_library": LIBRARY.format(send=SEND_BROKEN_FORMAT)})

    result = project.runpytest_subprocess("-o", "log_cli=true")

    result.assert_outcomes(failed=1)
    shown = section(result, "Captured stderr call")
    assert "--- Logging error ---" in shown
    [arguments] = [line for line in shown.splitlines() if line.startswith("Arguments:")]
    assert arguments == "Arguments: ('***', '***')"
    assert TOKEN not in result.stdout.str() + result.stderr.str()

    project.makepyfile(**{"tests/test_library": LIBRARY.format(send=SEND_SPLIT_BROKEN_FORMATS)})

    result = project.runpytest_subprocess("-o", "log_cli=true")

    shown = section(result, "Captured stderr call")
    split = [line for line in shown.splitlines() if line.startswith("Arguments:")]
    # One "Arguments:" line for each of the three calls, in their order.
    assert split == ["Arguments: ('***',)", "Arguments: ('***',)", "Arguments: ('***', '***', '***')"]
    assert shown.count("--- Logging error ---") == 3
    assert TOKEN not in result.stdout.str() + result.stderr.str()
    result.assert_outcomes(failed=1)


def test_a_broken_call_shows_no_argument_and_still_fails_its_test(project: pytest.Pytester) -> None:
    """Each argument of a broken call prints as *** in its own place, and the call still fails its test.

    The number of arguments and the keys of a dict stay. The header's name may be an argument together with its
    separator, bytes, a value in a dict, or the whole format string.
    """
    project.makepyfile(**{"tests/test_library": LIBRARY.format(send=SEND_OTHER_BROKEN_FORMATS)})

    result = project.runpytest_subprocess("-o", "log_cli=true")

    shown = section(result, "Captured stderr call")
    # One report and one "Arguments:" line for each of the six calls, in their order.
    assert [line for line in shown.splitlines() if line.startswith("Arguments:")] == [
        "Arguments: ('***', '***')",
        "Arguments: ('***', '***', '***')",
        "Arguments: {'h': '***', 'v': '***'}",
        "Arguments: ('***',)",
        "Arguments: {'v': '***'}",
        "Arguments: ('***',)",
    ]
    assert shown.count("--- Logging error ---") == 6
    assert TOKEN not in result.stdout.str() + result.stderr.str()
    result.assert_outcomes(failed=1)

    project.makepyfile(**{"tests/test_library": BROKEN_CALLS})

    result = project.runpytest_subprocess()

    result.assert_outcomes(failed=2)


def test_an_argument_that_cannot_be_printed_does_not_break_the_test(project: pytest.Pytester) -> None:
    """Logging an object whose repr() raises leaves the test passing, and prints no header value."""
    project.makepyfile(**{"tests/test_unprintable": UNPRINTABLE})

    result = project.runpytest_subprocess("-o", "log_cli=true")

    result.assert_outcomes(passed=1)
    assert "WARNING  thirdparty:" in section(result, "live log call")
    assert TOKEN not in result.stdout.str() + result.stderr.str()
