"""P0-06: markers, strict config and the environment's policy (sections 7 and 14).

Each test writes a small project with a copy of the repo's own pyproject.toml and runs pytest in a process of
its own, so the plugin loads through its installed entry point, as it does for product tests.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

pytest_plugins = ["pytester"]

REPO_ROOT = Path(__file__).resolve().parents[2]

SETTINGS = """
[apps.shop]
base_url = "http://localhost:8000"
api_url = "http://localhost:8000/api"
"""

PASSING = """
def test_{name}():
    pass
"""

DATA_TESTS = """
import pytest


@pytest.mark.destructive
def test_resets():
    pass


def test_reads():
    pass
"""

ORDER_TESTS = """
import pytest


@pytest.mark.prod_safe
def test_health():
    pass


def test_lists():
    pass


@pytest.mark.destructive
def test_resets():
    pass
"""

MARKING_CONFTEST = """
import pytest


def pytest_collection_modifyitems(items):
    for item in items:
        if item.name == "test_resets":
            item.add_marker(pytest.mark.destructive)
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


def test_a_misspelt_marker_fails_collection(project: pytest.Pytester) -> None:
    """A marker nobody registered stops the run and is named; spelt right, the same test runs."""
    source = """
    import pytest


    @pytest.mark.{marker}
    def test_pays():
        pass
    """
    project.makepyfile(**{"tests/test_misspelt": source.format(marker="smok")})

    result = project.runpytest_subprocess()

    assert result.ret == pytest.ExitCode.INTERRUPTED
    result.assert_outcomes(errors=1)
    assert "'smok'" in result.stdout.str()

    project.makepyfile(**{"tests/test_misspelt": source.format(marker="smoke")})

    result = project.runpytest_subprocess()

    assert result.ret == pytest.ExitCode.OK
    result.assert_outcomes(passed=1)


def test_a_destructive_test_runs_only_where_the_environment_allows_it(project: pytest.Pytester) -> None:
    """By default a destructive test is deselected; an environment with allow_destructive runs it.

    An empty --env, as an unset variable in a CI call gives, is no environment: it stops the run instead of
    falling back to local.
    """
    project.makepyfile(**{"tests/test_data": DATA_TESTS})
    project.makefile(".toml", **{"config/envs/staging": "allow_destructive = true\n"})

    result = project.runpytest_subprocess("-v")

    result.assert_outcomes(passed=1, deselected=1)
    result.stdout.fnmatch_lines(["*::test_reads PASSED*"])

    result = project.runpytest_subprocess("--env", "staging")

    result.assert_outcomes(passed=2)

    result = project.runpytest_subprocess("--env", "")

    assert result.ret == pytest.ExitCode.USAGE_ERROR
    assert "QAKIT__ENV" in result.stdout.str() + result.stderr.str()


def test_naming_a_destructive_test_by_its_id_does_not_run_it(project: pytest.Pytester) -> None:
    """Asking for a destructive test by its node ID doesn't get around the policy."""
    project.makepyfile(**{"tests/test_data": DATA_TESTS})

    result = project.runpytest_subprocess("tests/test_data.py::test_resets")

    result.assert_outcomes(deselected=1)
    assert result.ret == pytest.ExitCode.NO_TESTS_COLLECTED


def test_a_destructive_marker_added_by_a_conftest_counts(project: pytest.Pytester) -> None:
    """A test that a conftest marks destructive at collection is deselected like any other."""
    project.makepyfile(
        **{
            "tests/conftest": MARKING_CONFTEST,
            "tests/test_marked_later": "def test_resets():\n    pass\n\n\ndef test_reads():\n    pass\n",
        }
    )

    result = project.runpytest_subprocess("-v")

    result.assert_outcomes(passed=1, deselected=1)
    result.stdout.fnmatch_lines(["*::test_reads PASSED*"])


@pytest.mark.parametrize("chosen_by", ["option", "variable", "dotenv-from-a-subfolder"])
def test_in_prod_only_prod_safe_tests_run(
    project: pytest.Pytester, monkeypatch: pytest.MonkeyPatch, chosen_by: str
) -> None:
    """With env=prod only prod_safe tests run, even where destructive ones are allowed.

    The last case starts pytest in tests/api/ while only the .env at the project root says prod.
    """
    project.makepyfile(**{"tests/api/test_orders": ORDER_TESTS})
    monkeypatch.setenv("QAKIT__ALLOW_DESTRUCTIVE", "true")
    args = ["-v"]
    if chosen_by == "option":
        args += ["--env", "prod"]
    elif chosen_by == "variable":
        monkeypatch.setenv("QAKIT__ENV", "prod")
    else:
        project.path.joinpath(".env").write_text("QAKIT__ENV=prod\n")
        monkeypatch.chdir(project.path / "tests" / "api")

    result = project.runpytest_subprocess(*args)

    assert result.ret == pytest.ExitCode.OK, result.stderr.str()
    result.assert_outcomes(passed=1, deselected=2)
    result.stdout.fnmatch_lines(["*::test_health PASSED*"])


@pytest.mark.parametrize(
    ("settings", "args", "variable"),
    [
        pytest.param("", [], "QAKIT__APPS", id="no-apps"),
        pytest.param(SETTINGS, ["--env", "qa"], "QAKIT__ENV", id="unknown-env"),
    ],
)
def test_invalid_settings_stop_the_run_and_name_the_variable(
    project: pytest.Pytester, settings: str, args: list[str], variable: str
) -> None:
    """Missing or invalid settings end the run before any test, naming the variable to set."""
    project.path.joinpath("config", "base.toml").write_text(settings)
    project.makepyfile(**{"tests/test_settings_needed": PASSING.format(name="opens")})

    result = project.runpytest_subprocess(*args)

    assert result.ret == pytest.ExitCode.USAGE_ERROR
    output = result.stdout.str() + result.stderr.str()
    assert variable in output
    assert "Traceback" not in output
    assert "passed" not in output


@pytest.mark.parametrize(
    ("variable", "value"),
    [
        pytest.param("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1", id="autoload-off"),
        pytest.param("PYTEST_ADDOPTS", "-p no:qakit", id="blocked-by-name"),
    ],
)
def test_a_run_with_the_plugin_switched_off_stops(
    project: pytest.Pytester, monkeypatch: pytest.MonkeyPatch, variable: str, value: str
) -> None:
    """A run that would apply no policy, because the plugin isn't loaded, stops and says what is missing."""
    project.makepyfile(**{"tests/test_unguarded": PASSING.format(name="opens")})
    monkeypatch.setenv(variable, value)

    result = project.runpytest_subprocess()

    assert result.ret == pytest.ExitCode.USAGE_ERROR
    assert "required plugins: qakit" in result.stdout.str() + result.stderr.str()


@pytest.mark.parametrize(
    ("folder", "marker"),
    [
        ("ui", "ui"),
        ("api", "api"),
        ("contract", "contract"),
        ("integration", "integration"),
        ("performance", "perf"),
        ("security", "security"),
        ("ui/a11y", "a11y"),
        ("ui/visual", "visual"),
        ("resilience", "resilience"),
        ("mobile", "mobile"),
        ("ai_evals", "ai_eval"),
        ("synthetic", "synthetic"),
    ],
)
def test_a_test_gets_its_type_marker_from_its_folder(project: pytest.Pytester, folder: str, marker: str) -> None:
    """A test under tests/<folder>/, however deep, is selected by its type's marker without declaring it."""
    project.makepyfile(
        **{
            f"tests/{folder}/rest/test_typed": PASSING.format(name="typed"),
            "tests/test_untyped": PASSING.format(name="untyped"),
        }
    )

    result = project.runpytest_subprocess("-v", "-m", marker)

    result.assert_outcomes(passed=1, deselected=1)
    result.stdout.fnmatch_lines(["*::test_typed PASSED*"])


def test_accessibility_and_visual_tests_are_not_ui_tests(project: pytest.Pytester) -> None:
    """A test has one type: -m ui leaves out tests/ui/a11y and tests/ui/visual, the folder tests/ui doesn't."""
    project.makepyfile(
        **{
            "tests/ui/test_login": PASSING.format(name="logs_in"),
            "tests/ui/a11y/test_contrast": PASSING.format(name="contrast"),
            "tests/ui/visual/test_header": PASSING.format(name="header"),
        }
    )

    result = project.runpytest_subprocess("-v", "-m", "ui")

    result.assert_outcomes(passed=1, deselected=2)
    result.stdout.fnmatch_lines(["*::test_logs_in PASSED*"])

    result = project.runpytest_subprocess("tests/ui")

    result.assert_outcomes(passed=3)


def test_a_folder_outside_tests_gives_no_type_marker(project: pytest.Pytester) -> None:
    """Only folders under tests/ name a type: an api folder elsewhere marks nothing."""
    project.makepyfile(
        **{
            "tests/api/test_inside": PASSING.format(name="inside"),
            "checks/api/test_outside": PASSING.format(name="outside"),
        }
    )

    result = project.runpytest_subprocess("-v", "-m", "api", "tests", "checks")

    result.assert_outcomes(passed=1, deselected=1)
    result.stdout.fnmatch_lines(["*::test_inside PASSED*"])
