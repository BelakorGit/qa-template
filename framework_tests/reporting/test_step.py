"""P0-07: the `@step` decorator, an Allure step plus a log line (sections 8 and 15).

Most tests write a small project with a copy of the repo's own pyproject.toml, run pytest in a process of its
own, and read the Allure results and the log it really wrote. Every secret here is made up, and the inner
tests build it from parts, since pytest prints the source of a failing test.
"""

from __future__ import annotations

import json
import os
from collections.abc import AsyncIterator, Callable, Iterator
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

SIGN_IN_TESTS = """
from qakit.reporting import step


@step("Sign in as {email}")
def sign_in(email, password="not-recorded"):
    return f"signed in {email}"


@step("Sign in as {email}")
def sign_in_guest(email="guest@shop.test"):
    return f"signed in {email}"


class LoginPage:
    @step("Sign in as {email}")
    def sign_in(self, email):
        return f"signed in {email}"


def test_positional():
    assert sign_in("ann@shop.test") == "signed in ann@shop.test"


def test_keyword():
    assert sign_in(password="not-recorded", email="bob@shop.test") == "signed in bob@shop.test"


def test_default():
    assert sign_in_guest() == "signed in guest@shop.test"


def test_method():
    assert LoginPage().sign_in("cat@shop.test") == "signed in cat@shop.test"
"""

NESTED_TESTS = """
from dataclasses import dataclass

from qakit.reporting import step


@dataclass
class User:
    email: str


@step("Add {item} to the cart")
def add_to_cart(item):
    pass


@step("Pay {amount:.2f}")
def pay(amount):
    pass


@step("Buy {item} as {user.email}")
def buy(user, item):
    add_to_cart(item)
    pay(19.5)


def test_buys():
    buy(User("ann@shop.test"), "socks")
"""

RAISING_TESTS = """
import pytest

from qakit.reporting import step


@step("Pay order {number}")
def pay(number, error):
    raise error


def test_the_card_is_declined():
    error = ValueError("card declined")
    with pytest.raises(ValueError, match="card declined") as caught:
        pay(7, error)
    assert caught.value is error


def test_the_total_is_wrong():
    error = AssertionError("wrong total")
    with pytest.raises(AssertionError, match="wrong total") as caught:
        pay(8, error)
    assert caught.value is error
"""

SECRET = "-".join(["fake", "step", "secret"])

# One decorated function and one call of it, with a secret among the arguments.
ONE_CALL_TEST = """
from dataclasses import dataclass

from pydantic import SecretStr

from qakit.reporting import step


def secret():
    return "-".join(["fake", "step", "secret"])


@dataclass
class Account:
    password: str


@dataclass
class Token:
    value: str


@step({title!r})
def use({parameter}):
    pass


def test_uses_it():
    use({argument})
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


def allure_results(folder: Path) -> dict[str, dict[str, Any]]:
    """The Allure result of each test of the project, by the test's name."""
    files = (folder / "reports/allure-results").glob("*-result.json")
    found = {result["name"]: result for result in (json.loads(file.read_text(encoding="utf-8")) for file in files)}
    assert found, "the run wrote no Allure results"
    return found


def outline(steps: list[dict[str, Any]]) -> list[tuple[str, str, list[Any]]]:
    """Each step's name, status and nested steps, in order."""
    return [(step["name"], step["status"], outline(step.get("steps", []))) for step in steps]


def step_lines(output: str) -> list[dict[str, Any]]:
    """The log lines of steps in the output of a run with --ci."""
    # pytest's progress marks can stand in front of a line, so each JSON object starts at its brace.
    lines = [json.loads(line[line.index("{") :]) for line in output.splitlines() if '"run_id"' in line]
    return [line for line in lines if line["event"] == "step"]


def test_a_decorated_function_is_a_step_with_the_formatted_title(project: pytest.Pytester) -> None:
    """The step's title holds the argument, unquoted, however it was passed; no argument is recorded beside it."""
    project.makepyfile(**{"tests/test_sign_in": SIGN_IN_TESTS})

    result = project.runpytest_subprocess()

    assert result.ret == pytest.ExitCode.OK, result.stdout.str()
    result.assert_outcomes(passed=4)
    results = allure_results(project.path)
    emails = {
        "test_positional": "ann@shop.test",
        "test_keyword": "bob@shop.test",
        "test_default": "guest@shop.test",
        "test_method": "cat@shop.test",
    }
    for test, email in emails.items():
        steps = results[test]["steps"]
        assert outline(steps) == [(f"Sign in as {email}", "passed", [])], test
        assert not steps[0].get("parameters"), test


def test_steps_inside_a_step_nest_and_titles_take_attributes_and_formats(project: pytest.Pytester) -> None:
    """A step called from a step shows under it; {user.email} and {amount:.2f} are filled in."""
    project.makepyfile(**{"tests/test_buying": NESTED_TESTS})

    result = project.runpytest_subprocess()

    assert result.ret == pytest.ExitCode.OK, result.stdout.str()
    result.assert_outcomes(passed=1)
    assert outline(allure_results(project.path)["test_buys"]["steps"]) == [
        (
            "Buy socks as ann@shop.test",
            "passed",
            [("Add socks to the cart", "passed", []), ("Pay 19.50", "passed", [])],
        )
    ]


def test_each_step_writes_one_log_line_with_its_title_duration_and_test(project: pytest.Pytester) -> None:
    """With --ci each call of a step is one JSON line: the title, how long it took and the test's ID."""
    project.makepyfile(**{"tests/test_buying": NESTED_TESTS})

    result = project.runpytest_subprocess("--ci", "-s")

    assert result.ret == pytest.ExitCode.OK, result.stdout.str()
    result.assert_outcomes(passed=1)
    lines = step_lines(result.stdout.str())
    assert sorted(line["title"] for line in lines) == [
        "Add socks to the cart",
        "Buy socks as ann@shop.test",
        "Pay 19.50",
    ]
    for line in lines:
        assert isinstance(line["duration_ms"], int | float)
        assert line["duration_ms"] >= 0
        assert line["test_id"] == "tests/test_buying.py::test_buys"
        assert "error" not in line


def test_a_step_that_raises_is_not_passed_and_raises_the_same_exception(project: pytest.Pytester) -> None:
    """The report shows the step as broken or failed, the log names the error's type, and the test gets it."""
    project.makepyfile(**{"tests/test_paying": RAISING_TESTS})

    result = project.runpytest_subprocess("--ci", "-s")

    assert result.ret == pytest.ExitCode.OK, result.stdout.str()
    result.assert_outcomes(passed=2)
    results = allure_results(project.path)
    assert outline(results["test_the_card_is_declined"]["steps"]) == [("Pay order 7", "broken", [])]
    assert outline(results["test_the_total_is_wrong"]["steps"]) == [("Pay order 8", "failed", [])]
    lines = step_lines(result.stdout.str())
    assert sorted((line["title"], line["error"]) for line in lines) == [
        ("Pay order 7", "ValueError"),
        ("Pay order 8", "AssertionError"),
    ]
    for line in lines:
        assert isinstance(line["duration_ms"], int | float)


@pytest.mark.parametrize(
    ("title", "parameter", "argument", "shown"),
    [
        pytest.param("Sign in", "password", "secret()", "Sign in", id="password-not-in-title"),
        pytest.param("Type {password}", "password", "secret()", "Type ***", id="password-in-title"),
        pytest.param("Call the API", "key", "SecretStr(secret())", "Call the API", id="secretstr-not-in-title"),
        pytest.param("Call the API with {key}", "key", "SecretStr(secret())", "Call the API with ***", id="secretstr"),
        pytest.param("Type {account.password}", "account", "Account(secret())", "Type ***", id="attribute"),
        pytest.param(
            "Send {header}", "header", "'Authorization: Bearer ' + secret()", "Send Authorization: ***", id="header"
        ),
        pytest.param(
            "Send {headers[Authorization]}",
            "headers",
            "{'Authorization': 'Bearer ' + secret()}",
            "Send ***",
            id="index-by-sensitive-name",
        ),
        pytest.param("Type {account[password]}", "account", "{'password': secret()}", "Type ***", id="index-password"),
        pytest.param("Use {token.value}", "token", "Token(secret())", "Use ***", id="attribute-of-sensitive-argument"),
        pytest.param("Use {token:06d}", "token", "424242", "Use ***", id="masked-number-format"),
    ],
)
def test_a_secret_reaches_neither_the_results_nor_the_log(
    project: pytest.Pytester, title: str, parameter: str, argument: str, shown: str
) -> None:
    """A secret argument is in no file of the results and no line of output; in a title it shows as ***."""
    inner = ONE_CALL_TEST.format(title=title, parameter=parameter, argument=argument)
    project.makepyfile(**{"tests/test_secret": inner})

    # -rP prints what a passing test logged, and allure-pytest also keeps it in a file beside the results.
    result = project.runpytest_subprocess("--ci", "-rP")

    assert result.ret == pytest.ExitCode.OK, result.stdout.str()
    result.assert_outcomes(passed=1)
    assert outline(allure_results(project.path)["test_uses_it"]["steps"]) == [(shown, "passed", [])]
    assert [line["title"] for line in step_lines(result.stdout.str())] == [shown]
    written = [file.read_text(encoding="utf-8") for file in (project.path / "reports/allure-results").iterdir()]
    assert any('"event": "step"' in text for text in written), "the captured log is not among the results"
    for text in [*written, result.stdout.str(), result.stderr.str()]:
        assert SECRET not in text


async def load_orders_later() -> None:
    """A coroutine function."""


def load_orders_one_by_one() -> Iterator[int]:
    """A generator function."""
    yield 1


async def load_orders_as_they_come() -> AsyncIterator[int]:
    """An async generator function."""
    yield 1


@pytest.mark.parametrize(
    "function",
    [
        pytest.param(load_orders_later, id="async"),
        pytest.param(load_orders_one_by_one, id="generator"),
        pytest.param(load_orders_as_they_come, id="async-generator"),
    ],
)
def test_a_function_that_works_after_it_returns_cannot_be_a_step(function: Callable[[], object]) -> None:
    """Decorating it raises TypeError with its name, because the step would end before the work does."""
    from qakit.reporting import step  # noqa: PLC0415 - so that a missing module fails each case by itself

    decorate = step("Load the orders")

    with pytest.raises(TypeError, match=function.__name__):
        decorate(function)
