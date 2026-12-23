"""The commit gate: a full pass through the loop commits, and every seeded shortcut is refused."""

from __future__ import annotations

import os
import subprocess
import sys

import pytest
from conftest import PASS, TEST, Repo, decision, git

COMMIT = "git commit -m 'feat(calc): add numbers [P1-01]'"


def reason(out: dict) -> str:
    return out.get("hookSpecificOutput", {}).get("permissionDecisionReason", "")


def test_the_whole_loop_commits(ready: Repo) -> None:
    assert decision(ready.gate(COMMIT)) is None
    assert decision(ready.gate("git add -A && " + COMMIT)) is None


def test_manual_check_for_agents_without_hooks(ready: Repo) -> None:
    ready.hook("commit_gate.py", {}, "--check", "feat(calc): add numbers [P1-01]")
    assert "commit gate: pass" in ready.stdout


@pytest.mark.parametrize(
    "command",
    [
        "git commit -m 'add numbers'",
        "git commit -m 'feat(calc): add numbers'",
        "git commit -m 'feat(calc): add numbers [P9-99]'",
        "git commit -n -m 'feat(calc): add numbers [P1-01]'",
        "git commit -F msg.txt",
        "git -c core.hooksPath=/dev/null commit -m 'feat(calc): add numbers [P1-01]'",
    ],
)
def test_bad_commands_are_refused(ready: Repo, command: str) -> None:
    assert decision(ready.gate(command)) == "deny", command


def test_unstaged_work_is_refused(ready: Repo) -> None:
    ready.write("pkg/extra.py", "X = 1\n")
    assert "Stage every change" in reason(ready.gate(COMMIT))


def test_a_change_after_verify_needs_verify_and_review_again(ready: Repo) -> None:
    ready.write("pkg/calc.py", "def add(a, b):\n    return b + a\n")
    git(ready.root, "add", "-A")
    out = reason(ready.gate(COMMIT))
    assert "No passing `just verify`" in out and "No code-reviewer record" in out


def test_open_blocker_is_refused(ready: Repo) -> None:
    finding = {
        "severity": "blocker",
        "file": "pkg/calc.py",
        "line": 2,
        "rule": "REVIEW.md",
        "message": "wrong",
    }
    ready.subagent(
        "code-reviewer",
        {"verdict": "changes_requested", "summary": "Bug.", "findings": [finding]},
    )
    assert "code-reviewer left 1 blocker" in reason(ready.gate(COMMIT))


def test_missing_log_line_is_refused(ready: Repo) -> None:
    ready.write("docs/progress/LOG.md", "# Log\n")
    git(ready.root, "add", "-A")
    assert "LOG.md" in reason(ready.gate(COMMIT))


def test_test_changed_after_the_test_writer_is_refused(ready: Repo) -> None:
    ready.write("tests/test_calc.py", TEST.replace("    assert add(-1, 1) == 0\n", ""))
    git(ready.root, "add", "-A")
    assert "changed after the test-writer" in reason(ready.gate(COMMIT))


def test_weakened_committed_test_is_refused(ready: Repo) -> None:
    assert decision(ready.gate(COMMIT)) is None
    git(ready.root, "commit", "-qm", "feat(calc): add numbers [P1-01]")
    ready.write("tests/test_calc.py", TEST.replace("    assert add(-1, 1) == 0\n", ""))
    ready.write("docs/progress/LOG.md", "# Log\n- P1-01 add numbers\n- P1-01 follow-up\n")
    git(ready.root, "add", "-A")
    assert "lost assertions" in reason(ready.gate(COMMIT))


def test_code_without_tests_is_refused(repo: Repo) -> None:
    repo.prompt("/implement-task P1-01")
    repo.plan()
    repo.prompt("approve P1-01")
    repo.write("pkg/calc.py", "def add(a, b):\n    return a + b\n")
    repo.verify()
    repo.subagent("code-reviewer", PASS)
    repo.subagent("pattern-reviewer", PASS)
    repo.write("docs/progress/LOG.md", "# Log\n- P1-01\n")
    git(repo.root, "add", "-A")
    assert "test-writer wrote no tests" in reason(repo.gate(COMMIT))


def test_tests_that_never_failed_are_refused(repo: Repo) -> None:
    repo.prompt("/implement-task P1-01")
    repo.plan()
    repo.prompt("approve P1-01")
    repo.write("pkg/calc.py", "def add(a, b):\n    return a + b\n")  # code first: the tests pass at once
    repo.write("tests/test_calc.py", TEST)
    repo.subagent("test-writer", {**PASS, "tests": ["tests/test_calc.py::test_add"]})
    repo.verify("red")
    assert '"status":"fail"' in repo.stdout or not (repo.root / ".claude/state/red/P1-01.json").exists()
    repo.verify()
    repo.subagent("code-reviewer", PASS)
    repo.subagent("pattern-reviewer", PASS)
    repo.write("docs/progress/LOG.md", "# Log\n- P1-01\n")
    git(repo.root, "add", "-A")
    assert "never shown failing" in reason(repo.gate(COMMIT))


STANDINS = (".bashrc", ".mcp.json", ".vscode")


def test_verify_run_inside_the_sandbox_still_counts(ready: Repo) -> None:
    """The sandbox adds empty stand-ins while `just verify` runs; the record hook runs without them."""
    ready.write("pkg/calc.py", "def add(a, b):\n    return b + a\n")
    git(ready.root, "add", "-A")
    for name in STANDINS:
        ready.write(name, "")
    ready.hook("checks.py", {}, "verify", "green")
    for name in STANDINS:
        (ready.root / name).unlink()
    ready.hook(
        "record.py",
        {
            "hook_event_name": "PostToolUse",
            "tool_name": "Bash",
            "tool_input": {"command": "just verify"},
            "tool_response": {"stdout": ready.stdout},
        },
    )
    ready.subagent("code-reviewer", PASS)
    ready.subagent("pattern-reviewer", PASS)
    assert decision(ready.gate(COMMIT)) is None


def test_empty_sandbox_standins_are_not_untracked_work(ready: Repo) -> None:
    for name in STANDINS:
        ready.write(name, "")
    assert decision(ready.gate(COMMIT)) is None


def test_a_real_file_with_a_standin_name_still_counts(ready: Repo) -> None:
    ready.write(".mcp.json", '{"mcpServers": {}}\n')
    assert "Stage every change" in reason(ready.gate(COMMIT))


def test_check_without_a_message_prints_usage_instead_of_waiting(repo: Repo) -> None:
    """`commit_gate.py --check` run by hand with no message used to wait for hook input on stdin."""
    res = subprocess.run(
        [sys.executable, str(repo.root / ".claude/hooks/commit_gate.py"), "--check"],
        capture_output=True,
        check=False,
        text=True,
        stdin=subprocess.DEVNULL,
        cwd=repo.root,
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(repo.root)},
        timeout=30,
    )
    assert res.returncode == 2
    assert "usage" in (res.stdout + res.stderr).lower()
