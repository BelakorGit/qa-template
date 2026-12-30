"""The red run takes what the test-writer added or changed (P0-12).

A new test could never join a file whose tests already passed: the red run took the whole file and refused every
test that passed. Now a file that already existed runs only its new and changed tests while its code beside them,
such as helpers and fixtures, stays the same; a new file, or one whose other code changed, still runs whole.
"""

from __future__ import annotations

import json
from typing import Any

from conftest import PASS, TEST, Repo, decision, git

# Passes on the seeded pkg/calc.py, whose add() always returns 0.
OLD = "def test_zero():\n    from pkg.calc import add\n\n    assert add(0, 0) == 0\n"


def verify_result(repo: Repo, mode: str) -> dict[str, Any]:
    repo.hook("checks.py", {}, "verify", mode)
    line = next(ln for ln in reversed(repo.stdout.splitlines()) if ln.startswith("VERIFY-RESULT "))
    return json.loads(line.removeprefix("VERIFY-RESULT "))


def red_paths(result: dict[str, Any]) -> list[str]:
    return [word for run in result["runs"] for word in run["cmd"].split() if word.startswith("tests/")]


def seeded(repo: Repo, text: str = OLD) -> None:
    """tests/test_calc.py is at HEAD with a test that passes, and P1-01 is approved."""
    repo.write("tests/test_calc.py", text)
    git(repo.root, "add", "-A")
    git(repo.root, "commit", "-qm", "a test that passes")
    repo.prompt("/implement-task P1-01")
    repo.plan()
    repo.prompt("approve P1-01")


def test_a_new_test_joins_a_file_whose_tests_pass(repo: Repo) -> None:
    """Only the new test runs red, the gate takes the commit, and the green run takes the whole file."""
    seeded(repo)
    repo.write("tests/test_calc.py", OLD + "\n\n" + TEST)
    repo.subagent("test-writer", PASS)

    red = verify_result(repo, "red")
    assert red["status"] == "pass", repo.stdout
    assert red_paths(red) == ["tests/test_calc.py::test_add"]
    repo.verify("red")

    repo.write("pkg/calc.py", "def add(a, b):\n    return a + b\n")
    green = verify_result(repo, "green")
    assert green["status"] == "pass", repo.stdout
    assert all(paths == ["tests/test_calc.py"] for paths in map(lambda run: red_paths({"runs": [run]}), green["runs"]))
    repo.verify()
    repo.subagent("code-reviewer", PASS)
    repo.subagent("pattern-reviewer", PASS)
    repo.write("docs/progress/LOG.md", "# Log\n- P1-01 add numbers\n")
    git(repo.root, "add", "-A")
    assert decision(repo.gate("git commit -m 'feat(calc): add [P1-01]'")) is None, repo.stdout


def test_a_rewritten_test_runs_red_on_its_own(repo: Repo) -> None:
    seeded(repo)
    repo.write("tests/test_calc.py", OLD.replace("add(0, 0) == 0", "add(2, 2) == 4"))
    repo.subagent("test-writer", PASS)
    red = verify_result(repo, "red")
    assert red["status"] == "pass", repo.stdout
    assert red_paths(red) == ["tests/test_calc.py::test_zero"]


def test_a_changed_helper_runs_the_whole_file(repo: Repo) -> None:
    """The old test may now check something new, so it has to fail too."""
    seeded(repo, "ZERO = 0\n\n\n" + OLD)
    repo.write("tests/test_calc.py", "ZERO = 1 - 1\n\n\n" + OLD + "\n\n" + TEST)
    repo.subagent("test-writer", PASS)
    red = verify_result(repo, "red")
    assert red["status"] == "fail"
    assert red_paths(red) == ["tests/test_calc.py"]
    assert "already pass, so they prove nothing yet" in repo.stdout
    assert "test_zero" in repo.stdout


def test_a_docstring_or_new_file_is_no_reason_to_run_old_tests(repo: Repo) -> None:
    """A docstring is no code, and a file the test-writer made has only new tests."""
    seeded(repo)
    repo.write("tests/test_calc.py", '"""Adding numbers, now with a docstring."""\n\n' + OLD + "\n\n" + TEST)
    repo.write("tests/test_more.py", TEST.replace("test_add", "test_add_more"))
    repo.subagent("test-writer", PASS)
    red = verify_result(repo, "red")
    assert red["status"] == "pass", repo.stdout
    assert sorted(red_paths(red)) == ["tests/test_calc.py::test_add", "tests/test_more.py"]


def test_red_fails_when_the_test_writer_changed_no_test(repo: Repo) -> None:
    seeded(repo)
    repo.write("tests/test_calc.py", '"""Adding numbers."""\n\n' + OLD)
    repo.subagent("test-writer", PASS)
    red = verify_result(repo, "red")
    assert red["status"] == "fail"
    assert red["runs"] == []
    assert "hold no new or changed test" in repo.stdout


def finish(repo: Repo) -> dict[str, Any]:
    """The code, a green run, the reviews and the log line, then the gate."""
    repo.write("pkg/calc.py", "def add(a, b):\n    return a + b\n")
    repo.verify()
    repo.subagent("code-reviewer", PASS)
    repo.subagent("pattern-reviewer", PASS)
    repo.write("docs/progress/LOG.md", "# Log\n- P1-01 add numbers\n")
    git(repo.root, "add", "-A")
    return repo.gate("git commit -m 'feat(calc): add [P1-01]'")


def reason(out: dict[str, Any]) -> str:
    return out.get("hookSpecificOutput", {}).get("permissionDecisionReason", "")


def test_an_old_test_changed_after_the_red_run_needs_one_of_its_own(repo: Repo) -> None:
    """The phase 0 gate: the red run left the old tests of a file out, but was stored as having seen them, so an
    assertion added to one of them later passed the gate unseen."""
    seeded(repo)
    repo.write("tests/test_calc.py", OLD + "\n\n" + TEST)
    repo.subagent("test-writer", PASS)
    repo.verify("red")
    assert (repo.root / ".claude/state/red/P1-01.json").exists()
    later = OLD.replace("assert add(0, 0) == 0\n", "assert add(0, 0) == 0\n    assert add(1, 1) == 2\n")
    repo.write("tests/test_calc.py", later + "\n\n" + TEST)
    repo.subagent("test-writer", PASS)

    out = finish(repo)

    assert decision(out) == "deny"
    assert "tests/test_calc.py::test_zero changed after the red run, which didn't run it" in reason(out)


def test_a_helper_changed_after_the_red_run_needs_one_of_its_own(repo: Repo) -> None:
    """The old tests use the helper too, and the red run never ran them."""
    seeded(repo, "ZERO = 0\n\n\n" + OLD)
    repo.write("tests/test_calc.py", "ZERO = 0\n\n\n" + OLD + "\n\n" + TEST)
    repo.subagent("test-writer", PASS)
    repo.verify("red")
    repo.write("tests/test_calc.py", "ZERO = 1 - 1\n\n\n" + OLD + "\n\n" + TEST)
    repo.subagent("test-writer", PASS)

    out = finish(repo)

    assert decision(out) == "deny"
    assert "tests/test_calc.py: its helpers or fixtures changed after the red run" in reason(out)


def test_a_reworded_docstring_of_a_test_is_no_change(repo: Repo) -> None:
    seeded(repo, OLD.replace("def test_zero():\n", 'def test_zero():\n    """Zero."""\n'))
    repo.write(
        "tests/test_calc.py",
        OLD.replace("def test_zero():\n", 'def test_zero():\n    """Nothing."""\n') + "\n\n" + TEST,
    )
    repo.subagent("test-writer", PASS)
    red = verify_result(repo, "red")
    assert red["status"] == "pass", repo.stdout
    assert red_paths(red) == ["tests/test_calc.py::test_add"]


def test_a_test_file_that_doesnt_parse_is_no_red_run(repo: Repo) -> None:
    """Its tests error out at collection, which says nothing about the change."""
    repo.prompt("/implement-task P1-01")
    repo.plan()
    repo.prompt("approve P1-01")
    repo.write("tests/test_calc.py", TEST + "\ndef test_broken(:\n    pass\n")
    repo.subagent("test-writer", PASS)
    red = verify_result(repo, "red")
    assert red["status"] == "fail"
    assert "don't parse" in repo.stdout
