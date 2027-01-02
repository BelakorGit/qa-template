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
    # The gate judges the index before the command runs, so it can't see what this `git add` stages.
    assert decision(ready.gate("git add -A && " + COMMIT)) == "deny"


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
    assert "No passing `just verify`" in out
    assert "No code-reviewer record" in out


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


def again(ready: Repo, test: str) -> dict[str, object]:
    """The test-writer changes its test after green; verify and review run again, then commit."""
    ready.write("tests/test_calc.py", test)
    ready.subagent("test-writer", {**PASS, "tests": ["tests/test_calc.py::test_add"]})
    ready.verify()
    ready.subagent("code-reviewer", PASS)
    ready.subagent("pattern-reviewer", PASS)
    git(ready.root, "add", "-A")
    return ready.gate(COMMIT)


def test_a_test_strengthened_after_red_still_counts(ready: Repo) -> None:
    """Red saw each of these assertions fail or run; one more assertion can't make the test pass early."""
    assert decision(again(ready, TEST + "    assert add(0, 0) == 0\n")) is None


def test_a_test_added_after_red_needs_its_own_red_run(ready: Repo) -> None:
    extra = "\n\ndef test_add_zero():\n    from pkg.calc import add\n\n    assert add(0, 0) == 0\n"
    out = again(ready, TEST + extra)
    assert decision(out) == "deny"
    assert "test_add_zero was added after the red run" in reason(out)


def test_an_assertion_rewritten_after_red_needs_its_own_red_run(ready: Repo) -> None:
    out = again(ready, TEST.replace("assert add(-1, 1) == 0", "assert add(-1, 1) >= 0"))
    assert decision(out) == "deny"
    assert "test_add lost or changed an assertion" in reason(out)


def test_the_first_message_is_the_subject(ready: Repo) -> None:
    out = ready.gate(COMMIT + ' -m "Co-Authored-By: Claude <noreply@anthropic.com>"')
    assert decision(out) is None


def test_an_options_value_is_no_option(ready: Repo) -> None:
    """The fourth round of the phase 0 gate: the gate's own loop took the `-a` of `--trailer -a` for --all, so it
    let through a commit that leaves out a change git doesn't stage (24)."""
    ready.write("pkg/calc.py", "def add(a, b):\n    return b + a\n")
    out = ready.gate("git commit --trailer -a -m 'feat(calc): add numbers [P1-01]'")
    assert decision(out) == "deny"
    assert "Stage every change" in reason(out)


def test_the_subject_is_the_first_message_git_gets(ready: Repo) -> None:
    """... and it took the `-m...` of `--trailer '-m...'` for the subject, which git never sees."""
    out = ready.gate("git commit --trailer '-mfeat(calc): add numbers [P1-01]' -m 'wip'")
    assert decision(out) == "deny"
    assert "got 'wip'" in reason(out)


def test_the_gate_reads_the_commit_as_written(ready: Repo) -> None:
    """The fifth round of the phase 0 gate: the gate joined lines before reading the commit, so it read a subject
    with the task id, while git keeps the backslash in the heredoc and gets `feat(calc): add \\` (18)."""
    out = ready.gate("git commit -m \"$(cat <<'EOF'\nfeat(calc): add \\\nnumbers [P1-01]\nEOF\n)\"")
    assert decision(out) == "deny"
    assert "Name the task" in reason(out)


def test_a_negated_option_is_refused(ready: Repo) -> None:
    """... and git takes `--no-message` for dropping the messages before it, and `--no-all` for undoing -a (24)."""
    out = ready.gate("git commit -m 'feat(calc): add numbers [P1-01]' --no-message -m wip")
    assert decision(out) == "deny"
    assert "`--no-message` isn't one of them" in reason(out)
    # The sixth round of the phase 0 gate: the reason is asserted, as a change before it was refused for the verify run
    out = ready.gate("git commit -a --no-all -m 'feat(calc): add numbers [P1-01]'")
    assert decision(out) == "deny"
    assert "`--no-all` isn't one of them" in reason(out)
    assert decision(ready.gate("git commit -a -m 'feat(calc): add numbers [P1-01]'")) is None


def test_the_subject_is_one_line(ready: Repo) -> None:
    """The seventh round of the phase 0 gate: git's subject goes on to the first blank line, so a second line
    before one is part of it, while a carriage return before a blank line is not."""
    out = ready.gate('git commit -m "feat(calc): add\nnumbers [P1-01]"')
    assert decision(out) == "deny"
    assert "on one line with a blank line after it" in reason(out)
    assert decision(ready.gate("git commit -m 'feat(calc): add numbers [P1-01]\r\n\r\nbody'")) is None


@pytest.mark.parametrize("mark", ["\u00a0", "\v", "\f", "\u2028"])
def test_a_blank_is_only_a_blank_to_git(ready: Repo, mark: str) -> None:
    """The eighth round of the phase 0 gate: git takes only space, tab, carriage return and newline for blanks, so a
    line of another mark goes on with the subject, and one at the subject's end stays in it."""
    out = ready.gate(f"git commit -m 'feat(calc): add numbers [P1-01]\n{mark}\nbody'")
    assert decision(out) == "deny"
    assert "on one line with a blank line after it" in reason(out)
    assert decision(ready.gate(f"git commit -m 'feat(calc): add numbers [P1-01]{mark}'")) == "deny"


def test_a_message_over_several_lines(ready: Repo) -> None:
    message = "feat(calc): add numbers [P1-01]\n\nCo-Authored-By: Claude <noreply@anthropic.com>"
    out = ready.gate(f'git commit -m "{message}"')
    assert decision(out) is None


@pytest.mark.parametrize("mark", ["\v", "\u2028"])
def test_the_subject_ends_where_git_ends_it(ready: Repo, mark: str) -> None:
    """git's subject ends at a newline, not at a vertical tab or U+2028, where splitlines() ended it (the sixth round
    of the phase 0 gate), so the task id before one isn't at the subject's end."""
    out = ready.gate(f"git commit -m 'feat(calc): add numbers [P1-01]{mark}and more'")
    assert decision(out) == "deny"
    assert "Name the task in a conventional commit" in reason(out)
    assert "and more'" in reason(out)  # the subject the gate read goes on past the mark


ROW = "| [P1-01](tasks/P1-01.md) | Add numbers | - | claude | {} |\n"


def test_a_done_task_needs_its_plan_row_done(ready: Repo) -> None:
    task = "docs/progress/tasks/P1-01.md"
    ready.write(task, ready.read(task).replace("status: todo", "status: done"))
    ready.write("docs/progress/PLAN.md", ROW.format("todo"))
    git(ready.root, "add", "-A")
    out = ready.gate(COMMIT)
    assert decision(out) == "deny"
    assert "PLAN.md" in reason(out)
    ready.write("docs/progress/PLAN.md", ROW.format("done"))
    git(ready.root, "add", "-A")
    assert decision(ready.gate(COMMIT)) is None


def test_config_flags_a_plan_row_that_disagrees(repo: Repo) -> None:
    task = "docs/progress/tasks/P1-01.md"
    repo.write(task, repo.read(task).replace("status: todo", "status: done"))
    repo.write("docs/progress/PLAN.md", ROW.format("todo"))
    repo.hook("checks.py", {}, "config")
    assert "PLAN.md says P1-01 is todo, but its task file says done" in repo.stdout
    repo.write("docs/progress/PLAN.md", ROW.format("done"))
    repo.hook("checks.py", {}, "config")
    assert "PLAN.md says P1-01" not in repo.stdout


OLD_TEST = "def test_old():\n    assert 1 + 1 == 2\n"


def test_an_existing_test_the_main_session_changed_stays_out_of_the_snapshot(repo: Repo) -> None:
    """P0-06: after the red run Claude changed one argument in an existing test, as its plan allowed.
    When a reviewer then sent a test back, that change had to come out before each hand-back, or
    the gate would have counted the whole file as the test-writer's new tests."""
    repo.write("tests/test_old.py", OLD_TEST)
    git(repo.root, "add", "-A")
    git(repo.root, "commit", "-qm", "an existing test")
    repo.prompt("/implement-task P1-01")
    repo.plan()
    repo.prompt("approve P1-01")
    repo.write("tests/test_calc.py", TEST)
    repo.subagent("test-writer", {**PASS, "tests": ["tests/test_calc.py::test_add"]})
    repo.verify("red")
    repo.write("pkg/calc.py", "def add(a, b):\n    return a + b\n")
    changed = OLD_TEST.replace("== 2\n", "== 2, 'still two'\n")
    assert decision(repo.edit("tests/test_old.py", changed)) is None
    repo.write("tests/test_old.py", changed)
    repo.edited("tests/test_old.py")
    # A reviewer sends the test back, and the test-writer only adds an assertion.
    repo.write("tests/test_calc.py", TEST + "    assert add(0, 0) == 0\n")
    repo.edited("tests/test_calc.py", agent="test-writer")
    repo.subagent("test-writer", {**PASS, "tests": ["tests/test_calc.py::test_add"]})
    repo.verify()
    repo.subagent("code-reviewer", PASS)
    repo.subagent("pattern-reviewer", PASS)
    repo.write("docs/progress/LOG.md", "# Log\n- P1-01 add numbers\n")
    git(repo.root, "add", "-A")
    assert decision(repo.gate(COMMIT)) is None, reason(repo.gate(COMMIT))
    # The change is still the main session's to edit, and the gate still compares it with HEAD.
    assert decision(repo.edit("tests/test_old.py", OLD_TEST.replace("assert", "pass  #"))) is None
    repo.write("tests/test_old.py", "def test_old():\n    pass\n")
    git(repo.root, "add", "-A")
    assert "lost assertions" in reason(repo.gate(COMMIT))
