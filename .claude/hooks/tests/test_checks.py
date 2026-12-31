"""checks.py: one pytest run per pytest configuration, and the base check before a task starts."""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path
from typing import Any

from conftest import PASS, TEST, Repo, git

ROOT_CONFIG = '[tool.pytest.ini_options]\naddopts = "--strict-markers"\nmarkers = ["slow: declared at the root only"]\n'
FRAMEWORK_CONFIG = "[pytest]\naddopts = --strict-markers\nmarkers =\n    fast: declared in framework_tests only\n"


def verify_result(repo: Repo, mode: str) -> dict[str, Any]:
    repo.hook("checks.py", {}, "verify", mode)
    line = next(ln for ln in reversed(repo.stdout.splitlines()) if ln.startswith("VERIFY-RESULT "))
    return json.loads(line.removeprefix("VERIFY-RESULT "))


def test_verify_runs_each_pytest_configuration_on_its_own(repo: Repo) -> None:
    """One pytest run reads one configuration, so framework_tests/ and tests/ run apart (ADR 0024).

    Each test uses a marker only its own configuration declares: together, under the root's
    configuration, the framework test would fail to collect.
    """
    repo.prompt("/implement-task P1-01")
    repo.plan()
    repo.prompt("approve P1-01")
    repo.write("pyproject.toml", ROOT_CONFIG)
    repo.write("framework_tests/pytest.ini", FRAMEWORK_CONFIG)
    repo.write("tests/test_calc.py", "import pytest\n\n\n@pytest.mark.slow\n" + TEST)
    repo.write("framework_tests/test_calc_fw.py", "import pytest\n\n\n@pytest.mark.fast\n" + TEST)
    repo.subagent("test-writer", PASS)

    red = verify_result(repo, "red")
    assert red["status"] == "pass", repo.stdout
    assert len(red["runs"]) == 2

    repo.write("pkg/calc.py", "def add(a, b):\n    return a + b\n")
    green = verify_result(repo, "green")
    assert green["status"] == "pass", repo.stdout
    assert len(green["runs"]) == 6  # three rounds of one run per configuration
    for run in green["runs"]:
        folders = {Path(word).parts[0] for word in run["cmd"].split() if word.endswith(".py") and "/" in word}
        assert len(folders) == 1, run["cmd"]


def test_red_fails_when_one_configuration_runs_no_test(repo: Repo) -> None:
    """With one run per configuration, a run that stops before its first test must not go unseen."""
    repo.prompt("/implement-task P1-01")
    repo.plan()
    repo.prompt("approve P1-01")
    repo.write("framework_tests/pytest.ini", "[pytest]\naddopts = --no-such-option\n")
    repo.write("tests/test_calc.py", TEST)
    repo.write("framework_tests/test_calc_fw.py", TEST)
    repo.subagent("test-writer", PASS)
    red = verify_result(repo, "red")
    assert red["status"] == "fail"
    assert "never ran: framework_tests/test_calc_fw.py" in repo.stdout


def test_base_finds_a_main_behind_github(repo: Repo, tmp_path: Path) -> None:
    """P0-06 began from a local main that lacked a merged pull request, and so from an old task file."""
    repo.hook("checks.py", {}, "base")
    assert "No origin remote" in repo.stdout

    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "-q", "--bare", "--initial-branch=main", str(origin)], check=True)
    git(repo.root, "remote", "add", "origin", str(origin))
    git(repo.root, "branch", "main")
    git(repo.root, "push", "-q", "origin", "main")
    repo.hook("checks.py", {}, "base")
    assert "base: ok" in repo.stdout

    # A pull request is merged on GitHub; this clone hasn't pulled it.
    other = tmp_path / "other"
    subprocess.run(["git", "clone", "-q", "-b", "main", str(origin), str(other)], check=True)
    (other / "NEWS.md").write_text("merged on GitHub\n")
    git(other, "add", "-A")
    git(other, "-c", "user.email=t@example.com", "-c", "user.name=T", "commit", "-qm", "merged")
    git(other, "push", "-q", "origin", "main")
    repo.hook("checks.py", {}, "base")
    assert "1 commit(s) behind origin/main" in repo.stdout
    assert "doesn't contain origin/main" in repo.stdout
    assert "git switch main && git pull --ff-only && git switch work && git merge --ff-only main" in repo.stdout

    git(repo.root, "switch", "-q", "main")
    git(repo.root, "merge", "-q", "--ff-only", "origin/main")
    git(repo.root, "switch", "-q", "work")
    repo.hook("checks.py", {}, "base")
    assert "behind" not in repo.stdout
    assert "work, doesn't contain origin/main" in repo.stdout
    git(repo.root, "merge", "-q", "--ff-only", "main")
    repo.hook("checks.py", {}, "base")
    assert "base: ok" in repo.stdout


def test_verify_says_whether_its_rounds_run_in_random_order(repo: Repo) -> None:
    """The phase 0 gate: CLAUDE.md and the recipe said "random order", but without pytest-randomly the three rounds
    ran in one order on one process, and nothing said so."""
    repo.prompt("/implement-task P1-01")
    repo.plan()
    repo.prompt("approve P1-01")
    repo.write("tests/test_calc.py", TEST)
    repo.subagent("test-writer", PASS)
    repo.write("pkg/calc.py", "def add(a, b):\n    return a + b\n")
    green = verify_result(repo, "green")
    randomly = importlib.util.find_spec("pytest_randomly") is not None  # the interpreter QA_BUILDER_PYTEST runs
    assert green["order"] == ("random" if randomly else "fixed")
    assert ("pytest-randomly" in repo.stdout) is not randomly, repo.stdout


def test_the_config_lint_compiles_every_regex_of_the_policy(repo: Repo) -> None:
    """The phase 0 gate found five regex keys of policy.toml that the lint skipped, such as secret_text."""
    policy = repo.root / ".claude/hooks/policy.toml"
    policy.write_text(policy.read_text().replace("secret_text = '", "secret_text = '(", 1))
    repo.hook("checks.py", {}, "config")
    assert "policy.toml: bad regex" in repo.stdout
