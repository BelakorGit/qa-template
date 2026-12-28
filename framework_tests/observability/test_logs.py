"""P0-05: logging with redaction and run context (sections 15 and 7).

Each test reads what the logger really printed. qakit.observability is imported by a fixture, so a missing
package fails each test on its own, and the same fixture puts structlog's setup back afterwards. The root
project declares neither structlog nor pydantic, so both are loaded by name. Every secret here is made up.
"""

from __future__ import annotations

import importlib
import json
import re
import subprocess
import sys
import threading
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

VALUE = "fake-value-0123"
REFERENCE = "secret://shop-admin-password"
TEST_ID = "tests/api/test_keys.py::TestApiKey::test_rotates"
CONTEXT_KEYS = ("run_id", "worker", "test_id", "correlation_id")

# The plan doesn't fix how the time is written: a clock time or an ISO date and time.
TIME = r"^(?:\d{4}-\d\d-\d\d[T ])?\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:?\d\d)?"

# A process that never calls configure_logging. It builds both secrets from parts, so that neither appears
# whole in a source line that a traceback could print.
UNCONFIGURED = """
from qakit.observability import get_logger


def sign_in():
    held = "-".join(["fake", "local", "value"])
    raise RuntimeError(f"sign-in failed after {len(held)} characters")


log = get_logger()
log.info("early request", headers={"Authorization": "-".join(["fake", "early", "header"])})
try:
    sign_in()
except RuntimeError:
    log.exception("sign in broke")
"""


class FakeResponse:
    """An object whose repr() shows the headers it carries."""

    def __repr__(self) -> str:
        return "<Response headers=" + str({"X-API-Key": VALUE}) + ">"


@pytest.fixture
def logs() -> Iterator[ModuleType]:
    """The package under test. structlog's setup from before the test is put back afterwards."""
    structlog = importlib.import_module("structlog")
    saved = structlog.get_config() if structlog.is_configured() else None
    yield importlib.import_module("qakit.observability")
    if saved is None:
        structlog.reset_defaults()
    else:
        structlog.configure(**saved)


def configured_logger(logs: ModuleType, *, ci: bool) -> Any:
    """A logger of a run "r" on worker "w"."""
    logs.configure_logging(run_id="r", worker="w", ci=ci)
    return logs.get_logger()


def json_lines(out: str) -> list[dict[str, Any]]:
    """Every printed line, each of which must be one JSON object."""
    return [json.loads(line) for line in out.splitlines()]


def secret_str(value: str) -> object:
    """A pydantic SecretStr."""
    return importlib.import_module("pydantic").SecretStr(value)


def local_value() -> str:
    """A secret for a local variable, built from parts so that no source line holds it whole."""
    return "-".join(("fake", "local", "value"))


def sign_in_and_fail() -> None:
    """Raise with a header in the message, while a local variable holds a secret."""
    held = local_value()
    raise RuntimeError(f"401 after {len(held)} characters, sent Authorization: Bearer {VALUE}")


def log_a_secret_str_and_auth_headers(log: Any) -> None:
    """One call that carries all three things the first acceptance check names."""
    headers = {"Authorization": f"Bearer {VALUE}", "Set-Cookie": f"sid={VALUE}", "Accept": "application/json"}
    log.info("request sent", value=secret_str(VALUE), headers=headers)


def test_a_secret_str_and_auth_headers_are_masked_in_ci_mode(
    logs: ModuleType, capsys: pytest.CaptureFixture[str]
) -> None:
    """In CI, a SecretStr, an Authorization header and a Set-Cookie header all print as ***."""
    log_a_secret_str_and_auth_headers(configured_logger(logs, ci=True))

    out = capsys.readouterr().out
    [line] = json_lines(out)
    assert line["value"] == "***"
    assert line["headers"] == {"Authorization": "***", "Set-Cookie": "***", "Accept": "application/json"}
    assert VALUE not in out


def test_a_secret_str_and_auth_headers_are_masked_in_local_mode(
    logs: ModuleType, capsys: pytest.CaptureFixture[str]
) -> None:
    """Locally, a SecretStr, an Authorization header and a Set-Cookie header all print as ***."""
    log_a_secret_str_and_auth_headers(configured_logger(logs, ci=False))

    out = capsys.readouterr().out
    assert re.search(r"\bvalue=\*\*\*(?=\s)", out)
    assert "'Authorization': '***'" in out
    assert "'Set-Cookie': '***'" in out
    assert "'Accept': 'application/json'" in out
    assert VALUE not in out


@pytest.mark.parametrize(
    "name",
    [
        "Proxy-Authorization",
        "Cookie",
        "X-API-Key",
        "api_key",
        "cookies",
        "password",
        "access_token",
        "client_secret",
        "private_key",
        "credentials",
    ],
)
def test_the_value_under_a_sensitive_name_is_masked(
    logs: ModuleType, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    """A sensitive name hides its value, as a keyword argument and deep inside a mapping."""
    log = configured_logger(logs, ci=True)

    log.info("sent", **{name: VALUE}, nested={"outer": {name: VALUE, "page": "home"}})

    out = capsys.readouterr().out
    [line] = json_lines(out)
    assert line[name] == "***"
    assert line["nested"] == {"outer": {name: "***", "page": "home"}}
    assert VALUE not in out


def test_headers_written_as_pairs_are_masked(logs: ModuleType, capsys: pytest.CaptureFixture[str]) -> None:
    """A header given as a (name, value) pair or as a name and value record is masked, and so are passwords.

    Records are how HAR files and Playwright's headers_array() hold headers, as objects or as JSON text.
    """
    log = configured_logger(logs, ci=True)

    log.info(
        "sent",
        headers=[("Authorization", VALUE), ("Accept", "application/json")],
        header=("Set-Cookie", VALUE),
    )

    out = capsys.readouterr().out
    [line] = json_lines(out)
    assert line["headers"] == [["Authorization", "***"], ["Accept", "application/json"]]
    assert line["header"] == ["Set-Cookie", "***"]
    assert VALUE not in out

    records = [
        {"Name": "Authorization", "Value": VALUE},
        {"value": VALUE, "name": "Set-Cookie"},
        {"name": "Accept", "value": "application/json"},
    ]
    as_json = json.dumps(
        [
            {"name": "Authorization", "value": VALUE},
            {"name": "Set-Cookie", "value": VALUE},
            {"name": "Accept", "value": "application/json"},
        ],
        indent=2,
    )

    log.info("sent", records=records)
    log.info("sent", body=as_json)
    log.info("sent", passwords=[VALUE])

    out = capsys.readouterr().out
    from_records, from_json, from_list = json_lines(out)
    assert from_records["records"] == [
        {"Name": "Authorization", "Value": "***"},
        {"value": "***", "name": "Set-Cookie"},
        {"name": "Accept", "value": "application/json"},
    ]
    assert "***" in from_json["body"]
    assert "application/json" in from_json["body"]
    assert from_list["passwords"] == "***"
    assert VALUE not in out


def test_a_header_in_bytes_is_masked(logs: ModuleType, capsys: pytest.CaptureFixture[str]) -> None:
    """A header whose name and value are bytes, as HTTP libraries keep them, is masked too."""
    log = configured_logger(logs, ci=True)

    log.info("sent", headers=[(b"authorization", VALUE.encode())])

    out = capsys.readouterr().out
    [line] = json_lines(out)
    assert line["headers"][0][1] == "***"
    assert VALUE not in out


def test_a_secret_reference_is_masked(logs: ModuleType, capsys: pytest.CaptureFixture[str]) -> None:
    """A SecretRef prints as ***, without the secret's name."""
    reference = importlib.import_module("qakit.config").SecretRef(REFERENCE)
    log = configured_logger(logs, ci=True)

    log.info("resolving", account=reference)

    out = capsys.readouterr().out
    [line] = json_lines(out)
    assert line["account"] == "***"
    assert "shop-admin-password" not in out


@pytest.mark.parametrize(
    ("thing", "kept"),
    [
        pytest.param(f"upstream said Authorization: Bearer {VALUE}", "upstream said", id="header-line"),
        pytest.param("upstream said client_secret=" + VALUE, "upstream said", id="client-secret"),
        pytest.param("upstream said private_key=" + VALUE, "upstream said", id="private-key"),
        pytest.param("upstream said " + str({"Set-Cookie": VALUE}), "upstream said", id="printed-dict"),
        pytest.param("upstream said " + json.dumps({"password": VALUE}), "upstream said", id="json"),
        pytest.param(
            "upstream said " + json.dumps({"body": json.dumps({"access_token": VALUE})}),
            "upstream said",
            id="json-inside-json",
        ),
        pytest.param("upstream said " + str(("Cookie", VALUE)), "upstream said", id="printed-pair"),
        pytest.param(FakeResponse(), "<Response", id="object-repr"),
    ],
)
def test_a_secret_written_in_text_is_masked(
    logs: ModuleType, capsys: pytest.CaptureFixture[str], thing: object, kept: str
) -> None:
    """A secret after a sensitive name is masked in a value and in a message, and the text before it stays."""
    log = configured_logger(logs, ci=True)

    log.info("request failed", detail=thing)
    log.info(str(thing))

    out = capsys.readouterr().out
    as_value, as_message = json_lines(out)
    for text in (as_value["detail"], as_message["event"]):
        assert kept in text
        assert "***" in text
    assert VALUE not in out


@pytest.mark.parametrize("ci", [True, False], ids=["ci", "local"])
def test_a_logged_exception_shows_no_secret(logs: ModuleType, capsys: pytest.CaptureFixture[str], ci: bool) -> None:
    """A traceback is printed with the header in its message masked and without any local variable."""
    log = configured_logger(logs, ci=ci)

    try:
        sign_in_and_fail()
    except RuntimeError:
        log.exception("sign in failed")

    out = capsys.readouterr().out
    assert "RuntimeError" in out
    assert "sign_in_and_fail" in out
    assert "***" in out
    assert VALUE not in out
    assert local_value() not in out


def test_logging_before_configure_logging_is_masked(tmp_path: Path) -> None:
    """A fresh process that never configures logging prints neither a header nor a local variable."""
    result = subprocess.run(
        [sys.executable, "-c", UNCONFIGURED],
        cwd=tmp_path,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )

    assert result.returncode == 0, result.stderr
    shown = result.stdout + result.stderr
    [early] = [line for line in result.stdout.splitlines() if "early request" in line]
    assert "***" in early
    for key in CONTEXT_KEYS:
        assert f"{key}=None" in early
    assert "sign in broke" in shown
    assert "RuntimeError" in shown
    assert "-".join(("fake", "early", "header")) not in shown
    assert local_value() not in shown


def test_logging_leaves_the_callers_data_unchanged(logs: ModuleType) -> None:
    """Masking works on a copy, both in a log call and in redact()."""
    headers = {"Authorization": VALUE, "Accept": "application/json"}
    pairs = [("Cookie", VALUE)]
    log = configured_logger(logs, ci=True)

    log.info("sent", headers=headers, pairs=pairs)
    masked = logs.redact(headers)

    assert masked == {"Authorization": "***", "Accept": "application/json"}
    assert headers == {"Authorization": VALUE, "Accept": "application/json"}
    assert pairs == [("Cookie", VALUE)]


def test_every_line_in_ci_mode_carries_the_run_context(logs: ModuleType, capsys: pytest.CaptureFixture[str]) -> None:
    """Each JSON line names its run, worker, test and request, also from a logger made before the setup."""
    early = logs.get_logger()
    log = configured_logger(logs, ci=True)

    with logs.log_context(test_id=TEST_ID, correlation_id="c-1"):
        early.info("from an early logger")
        log.warning("slow", seconds=3)
        try:
            sign_in_and_fail()
        except RuntimeError:
            log.exception("sign in failed")

    lines = json_lines(capsys.readouterr().out)
    assert len(lines) == 3
    for line in lines:
        assert {key: line[key] for key in CONTEXT_KEYS} == {
            "run_id": "r",
            "worker": "w",
            "test_id": TEST_ID,
            "correlation_id": "c-1",
        }


def test_the_context_is_null_outside_a_test_and_restored_after_a_nested_one(
    logs: ModuleType, capsys: pytest.CaptureFixture[str]
) -> None:
    """Outside log_context the test keys are null, and leaving an inner context brings the outer one back."""
    log = configured_logger(logs, ci=True)

    log.info("before")
    with logs.log_context(test_id="outer", correlation_id="c-outer"):
        with logs.log_context(test_id="inner", correlation_id="c-inner"):
            log.info("inside both")
        log.info("inside the outer one")
    log.info("after")

    lines = json_lines(capsys.readouterr().out)
    assert [tuple(line[key] for key in CONTEXT_KEYS) for line in lines] == [
        ("r", "w", None, None),
        ("r", "w", "inner", "c-inner"),
        ("r", "w", "outer", "c-outer"),
        ("r", "w", None, None),
    ]


def test_a_line_from_another_thread_names_the_run_and_worker(
    logs: ModuleType, capsys: pytest.CaptureFixture[str]
) -> None:
    """The run and worker belong to the process, so a thread's lines carry them too."""
    log = configured_logger(logs, ci=True)
    thread = threading.Thread(target=log.info, args=("from a thread",))

    thread.start()
    thread.join()

    [line] = json_lines(capsys.readouterr().out)
    assert set(CONTEXT_KEYS) <= set(line)
    assert (line["run_id"], line["worker"]) == ("r", "w")


def test_local_mode_prints_readable_lines(logs: ModuleType, capsys: pytest.CaptureFixture[str]) -> None:
    """Locally each line reads as time, level, message, the call's own values and then the run context."""
    log = configured_logger(logs, ci=False)

    log.info("signed in", user="a b", n=1)
    with logs.log_context(test_id="tests/ui/test_a.py::test_b", correlation_id="c-1"):
        log.warning("slow page", seconds=3)
    log.error("order failed", status=500)

    printed = re.sub(TIME, "<time>", capsys.readouterr().out, flags=re.MULTILINE)
    assert printed == (
        "<time> [info     ] signed in                      user='a b' n=1"
        " run_id=r worker=w test_id=None correlation_id=None\n"
        "<time> [warning  ] slow page                      seconds=3"
        " run_id=r worker=w test_id=tests/ui/test_a.py::test_b correlation_id=c-1\n"
        "<time> [error    ] order failed                   status=500"
        " run_id=r worker=w test_id=None correlation_id=None\n"
    )
