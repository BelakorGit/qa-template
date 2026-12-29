"""P0-07: Allure results, the report and its quality gate (section 15).

Each test writes a small project with a copy of the repo's own pyproject.toml and runs pytest in a process of
its own, without any Allure option. `just report build` then runs there with copies of the repo's justfile and
allurerc.yaml and a link to its node_modules, so `npm ci` must have run. It needs no network. Plain `just report`
is never run: it opens a browser and waits.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytest_plugins = ["pytester"]

REPO_ROOT = Path(__file__).resolve().parents[2]

SETTINGS = """
[apps.shop]
base_url = "http://localhost:8000"
api_url = "http://localhost:8000/api"
"""

ONE_TEST = """
def test_opens_the_shop():
    pass
"""

# As many tests as the quality gate asks for at least (section 15).
THIRTY_TESTS = """
import pytest


@pytest.mark.parametrize("number", range(30))
def test_order(number):
    pass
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


def add_report_files(folder: Path) -> None:
    """Give the project what `just report` needs: the repo's justfile, allurerc.yaml and Node packages."""
    for name in ("justfile", "allurerc.yaml"):
        assert (REPO_ROOT / name).is_file(), f"the repo has no {name}"
        shutil.copy(REPO_ROOT / name, folder / name)
    modules = REPO_ROOT / "node_modules"
    assert modules.is_dir(), "the repo has no node_modules: run `npm ci` first"
    link = folder / "node_modules"
    if sys.platform == "win32":
        # A symlink needs Developer Mode or extra rights there; a directory junction needs neither.
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(modules)], capture_output=True, check=True)
    else:
        link.symlink_to(modules, target_is_directory=True)


def build_report(folder: Path) -> subprocess.CompletedProcess[str]:
    """Run `just report build` in the project."""
    return subprocess.run(
        ["just", "report", "build"],
        cwd=folder,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        check=False,
    )


def test_a_sample_run_writes_results_and_just_report_builds_the_report(project: pytest.Pytester) -> None:
    """A plain pytest run leaves Allure results, and `just report build` turns them into a report with history."""
    project.makepyfile(**{"tests/test_sample": ONE_TEST})

    result = project.runpytest_subprocess()

    assert result.ret == pytest.ExitCode.OK, result.stdout.str()
    assert list(project.path.glob("reports/allure-results/*-result.json")), "the run wrote no Allure results"

    add_report_files(project.path)
    built = build_report(project.path)

    # The exit code is the quality gate's verdict, which one test doesn't pass.
    assert (project.path / "reports/allure-report/index.html").is_file(), built.stdout + built.stderr
    assert len((project.path / "reports/history.jsonl").read_text(encoding="utf-8").splitlines()) == 1


def test_a_run_that_collects_no_tests_fails_the_quality_gate(project: pytest.Pytester) -> None:
    """Thirty passing tests pass the gate; a run of none after them fails it on minTestsCount.

    So the results of the earlier run must be gone, or the gate would still count them.
    """
    add_report_files(project.path)
    tests = project.makepyfile(**{"tests/test_orders": THIRTY_TESTS})

    result = project.runpytest_subprocess()

    assert result.ret == pytest.ExitCode.OK, result.stdout.str()
    result.assert_outcomes(passed=30)
    built = build_report(project.path)
    assert built.returncode == 0, built.stdout + built.stderr

    tests.unlink()
    result = project.runpytest_subprocess()

    assert result.ret == pytest.ExitCode.NO_TESTS_COLLECTED, result.stdout.str()
    built = build_report(project.path)
    assert built.returncode == 1, built.stdout + built.stderr
    assert "minTestsCount" in built.stdout + built.stderr
