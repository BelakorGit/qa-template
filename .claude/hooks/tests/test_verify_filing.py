"""A `just verify` run is filed only from the bare recipe, and says so when it isn't filed (P0-14).

P0-14's red run passed, but the verifier ran `just verify red 2>&1`, which isn't the bare recipe, so record.py
dropped the result without a word. Nothing showed it until the commit gate refused the commit, and Claude couldn't
look for the record itself, as no shell command may read .claude/ through an interpreter.
"""

from __future__ import annotations

from typing import Any

from conftest import PASS, TEST, Repo


def started(repo: Repo) -> None:
    repo.prompt("/implement-task P1-01")
    repo.plan()
    repo.prompt("approve P1-01")
    repo.write("tests/test_calc.py", TEST)
    repo.subagent("test-writer", PASS)


def hand_to_record(repo: Repo, command: str) -> dict[str, Any]:
    """record.py after a Bash command, with the output of the last checks.py run."""
    return repo.hook(
        "record.py",
        {
            "hook_event_name": "PostToolUse",
            "tool_name": "Bash",
            "tool_input": {"command": command},
            "tool_response": {"stdout": repo.stdout},
        },
    )


def records(repo: Repo) -> str:
    repo.hook("checks.py", {}, "records")
    return repo.stdout


def test_a_red_run_that_isnt_the_bare_recipe_is_not_filed_and_says_so(repo: Repo) -> None:
    started(repo)
    repo.hook("checks.py", {}, "verify", "red")

    out = hand_to_record(repo, "just verify red 2>&1")

    red = repo.root / ".claude/state/red/P1-01.json"
    assert not red.exists()
    assert "not filed: only the bare `just verify`" in out["systemMessage"]
    assert out["hookSpecificOutput"]["additionalContext"] == out["systemMessage"]
    assert "red run of P1-01: none filed" in records(repo)

    repo.hook("checks.py", {}, "verify", "red")
    assert hand_to_record(repo, "just verify red") == {}
    assert red.exists()
    assert "red run of P1-01: filed" in records(repo)
    assert "for the test-writer's current tests" in repo.stdout


def test_a_run_whose_diff_changed_while_it_ran_is_not_filed_and_says_so(repo: Repo) -> None:
    started(repo)
    repo.write("pkg/calc.py", "def add(a, b):\n    return a + b\n")
    repo.hook("checks.py", {}, "verify", "green")
    repo.write("pkg/calc.py", "def add(a, b):\n    return b + a\n")

    out = hand_to_record(repo, "just verify")

    assert "not filed: the diff changed while it ran" in out["systemMessage"]
    assert "no record is filed for this diff" in records(repo)


def test_other_commands_say_nothing(repo: Repo) -> None:
    """The hook runs only for `just verify*`, but says nothing about another command if it ever gets one."""
    assert hand_to_record(repo, "just check") == {}
    assert hand_to_record(repo, "git status") == {}


def test_records_lists_what_is_filed_for_the_diff(repo: Repo) -> None:
    started(repo)
    repo.write("pkg/calc.py", "def add(a, b):\n    return a + b\n")
    repo.verify()
    repo.subagent("code-reviewer", PASS)

    listed = records(repo)

    assert "active task P1-01" in listed
    assert "verify-run: pass, filed under P1-01" in listed
    assert "code-reviewer: pass, filed under P1-01" in listed
