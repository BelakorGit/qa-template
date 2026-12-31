"""The task records are filed under: a person names it, and the hooks check it against the branch.

P0-09 began with a message that didn't start with /implement-task, so Claude Code ran neither the skill nor the
prompt hook's switch. The active task stayed P0-08, which was done, and P0-09's test snapshot and red run were
filed under P0-08. Now the typed command switches the task when it expands, a misplaced command is refused, a
done task can't become active again, and nothing is filed or checked while the branch is for another task or the
active one is already committed. On its own branch a committed task stays open, so /fix-ci can fix a red CI run
on its pull request.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from typing import Any

from conftest import PASS, TEST, Repo, decision, git

TASK = "docs/progress/tasks/P1-01.md"


def expand(repo: Repo, args: str) -> dict[str, Any]:
    """UserPromptExpansion: a person typed `/implement-task <args>`, and Claude Code expands the skill."""
    return repo.hook(
        "prompt_guard.py",
        {
            "hook_event_name": "UserPromptExpansion",
            "expansion_type": "slash_command",
            "command_name": "implement-task",
            "command_args": args,
            "command_source": "projectSettings",
            "prompt": f"/implement-task {args}",
        },
    )


def spawn(repo: Repo, agent: str) -> dict[str, Any]:
    """PreToolUse(Agent): the main session starts a subagent."""
    return repo.hook(
        "record.py",
        {
            "hook_event_name": "PreToolUse",
            "tool_name": "Agent",
            "tool_input": {"subagent_type": agent, "description": "Review", "prompt": "Review the diff."},
        },
    )


def active(repo: Repo) -> str | None:
    path = repo.root / ".claude/state/active_task"
    return path.read_text() if path.exists() else None


def mark_done(repo: Repo, *, commit: bool) -> None:
    repo.write(TASK, repo.read(TASK).replace("status: todo", "status: done"))
    if commit:
        git(repo.root, "add", "-A")
        git(repo.root, "commit", "-qm", "feat(calc): add numbers [P1-01]")


def test_the_typed_command_switches_the_task_when_it_expands(repo: Repo) -> None:
    out = expand(repo, "P1-01 with the notes below")
    assert out["hookSpecificOutput"]["hookEventName"] == "UserPromptExpansion"
    assert "Active task: P1-01" in out["hookSpecificOutput"]["additionalContext"]
    assert active(repo) == "P1-01"


def test_an_expansion_that_names_no_task_is_refused(repo: Repo) -> None:
    out = expand(repo, "the next one")
    assert out["decision"] == "block"
    assert active(repo) is None


def test_a_command_that_isnt_first_in_the_message_is_refused(repo: Repo) -> None:
    """Claude Code runs a slash command only from the message's first character, so neither the skill nor the
    switch would happen."""
    for prompt in (
        "\u200b/implement-task P1-01",
        "\ufeff/implement-task P1-01 and the notes",
        "```text\n/implement-task P1-01\n```",
        "Here is the next one.\n/implement-task P1-01",
        '"/implement-task P1-01"',
    ):
        out = repo.prompt(prompt)
        assert out.get("decision") == "block", repr(prompt)
        assert "Start the message with /implement-task P1-01" in out["reason"]
    assert active(repo) is None


def test_the_command_named_inside_a_sentence_passes(repo: Repo) -> None:
    assert repo.prompt("Once this is merged I'll type /implement-task P1-01.") == {}
    assert active(repo) is None


def test_a_done_task_cant_become_active_again(repo: Repo) -> None:
    mark_done(repo, commit=True)
    for out in (repo.prompt("/implement-task P1-01"), expand(repo, "P1-01")):
        assert out["decision"] == "block"
        assert "P1-01 is done" in out["reason"]
    assert active(repo) is None


def test_nothing_is_filed_while_the_branch_is_for_another_task(repo: Repo) -> None:
    """The P0-09 case: the branch is for one task, and the active task is another."""
    repo.prompt("/implement-task P1-01")
    git(repo.root, "switch", "-q", "-c", "task/P1-02")
    out = spawn(repo, "test-writer")
    assert decision(out) == "deny"
    reason = out["hookSpecificOutput"]["permissionDecisionReason"]
    assert "The branch is task/P1-02, but the active task is P1-01" in reason
    assert "/implement-task P1-02 as the very first characters of a message" in reason
    repo.write("tests/test_calc.py", TEST)
    assert "was not filed" in repo.subagent("test-writer", PASS)["systemMessage"]
    assert not (repo.root / ".claude/state/snapshots").exists()
    assert not (repo.root / ".claude/state/records").exists()
    repo.hook("checks.py", {}, "verify", "red")
    assert '"status":"fail"' in repo.stdout
    assert "The branch is task/P1-02" in repo.stdout


def test_nothing_is_filed_under_a_task_that_is_committed(repo: Repo) -> None:
    repo.prompt("/implement-task P1-01")
    mark_done(repo, commit=True)
    assert decision(spawn(repo, "code-reviewer")) == "deny"
    out = repo.handback("code-reviewer", json.dumps(PASS))
    assert "P1-01 is done and committed" in out["systemMessage"]
    assert not (repo.root / ".claude/state/records").exists()
    repo.hook("checks.py", {}, "verify", "green")
    assert '"status":"fail"' in repo.stdout
    context = repo.hook("session_context.py", {"hook_event_name": "SessionStart", "source": "startup"})
    assert "P1-01 is done and committed" in context["hookSpecificOutput"]["additionalContext"]


def test_a_committed_task_is_still_fixed_on_its_own_branch(repo: Repo) -> None:
    """P0-12 can only meet the Windows job on its pull request: a red CI run is fixed on task/<id> after the commit."""
    repo.prompt("/implement-task P1-01")
    git(repo.root, "switch", "-q", "-c", "task/P1-01")
    mark_done(repo, commit=True)
    for agent in ("verifier", "test-writer", "code-reviewer"):
        assert spawn(repo, agent) == {}, agent
    assert repo.subagent("code-reviewer", PASS) == {}
    assert list((repo.root / ".claude/state/records").glob("*/code-reviewer.json"))
    repo.hook("checks.py", {}, "verify", "green")
    assert "done and committed" not in repo.stdout
    assert '"task":"P1-01"' in repo.stdout
    context = repo.hook("session_context.py", {"hook_event_name": "SessionStart", "source": "startup"})
    assert "run /fix-ci on this branch" in context["hookSpecificOutput"]["additionalContext"]
    # The task still can't be started again, and once it is merged and the person is on main, nothing is filed.
    assert repo.prompt("/implement-task P1-01")["decision"] == "block"
    git(repo.root, "switch", "-q", "work")
    git(repo.root, "merge", "-q", "--ff-only", "task/P1-01")
    assert decision(spawn(repo, "code-reviewer")) == "deny"


def test_a_task_marked_done_but_not_committed_still_files(repo: Repo) -> None:
    """Step 8 sets status: done before the commit, and a refused commit may need another review."""
    repo.prompt("/implement-task P1-01")
    mark_done(repo, commit=False)
    assert spawn(repo, "code-reviewer") == {}
    assert repo.subagent("code-reviewer", PASS) == {}
    assert list((repo.root / ".claude/state/records").glob("*/code-reviewer.json"))


def test_other_subagents_start_freely(repo: Repo) -> None:
    repo.prompt("/implement-task P1-01")
    mark_done(repo, commit=True)
    assert spawn(repo, "Explore") == {}
    assert spawn(repo, "general-purpose") == {}


def _gate_reason(out: dict[str, Any]) -> str:
    return out.get("hookSpecificOutput", {}).get("permissionDecisionReason", "")


def test_the_gate_takes_the_task_from_the_active_task_not_the_message_alone(ready: Repo) -> None:
    """The phase 0 gate: the gate read the task from the message and compared it with nothing, so a commit could name
    a task whose plan, tests and records were not the change's."""
    ready.write("docs/progress/tasks/P1-02.md", ready.read(TASK).replace("id: P1-01", "id: P1-02"))
    ready.write("docs/progress/LOG.md", "# Log\n- P1-01 add numbers\n- P1-02 more\n")
    git(ready.root, "add", "-A")

    out = ready.gate("git commit -m 'feat(calc): add numbers [P1-02]'")

    assert decision(out) == "deny"
    assert "The message names P1-02, but the active task is P1-01" in _gate_reason(out)


def test_the_gate_refuses_a_branch_for_another_task(ready: Repo) -> None:
    git(ready.root, "switch", "-q", "-c", "task/P1-02")

    out = ready.gate("git commit -m 'feat(calc): add numbers [P1-01]'")

    assert decision(out) == "deny"
    assert "the branch task/P1-02 is for P1-02" in _gate_reason(out)


def test_the_gate_refuses_records_filed_under_another_task(ready: Repo) -> None:
    """A record carries the task it was filed under; one for the same diff under another task proves nothing here."""
    for path in (ready.root / ".claude/state/records").glob("*/code-reviewer.json"):
        path.write_text(json.dumps({**json.loads(path.read_text()), "task": "P1-02"}))

    out = ready.gate("git commit -m 'feat(calc): add numbers [P1-01]'")

    assert decision(out) == "deny"
    assert "The code-reviewer record for this diff was filed under P1-02, not P1-01" in _gate_reason(out)


def test_without_the_hooks_the_gate_by_hand_passes_bookkeeping_on_a_task_branch(repo: Repo) -> None:
    """An agent without Claude Code hooks has no active task, so the branch's task can't be compared with one: the
    second round of the phase 0 gate found that the gate by hand then refused every commit on task/<id>."""
    git(repo.root, "switch", "-q", "-c", "task/P1-01")
    repo.write("docs/progress/LOG.md", "# Log\n- P1-01 add numbers\n")
    git(repo.root, "add", "-A")

    result = subprocess.run(
        [sys.executable, str(repo.root / ".claude/hooks/commit_gate.py"), "--check", "docs(log): a line [P1-01]"],
        cwd=repo.root,
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(repo.root)},
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "commit gate: pass" in result.stdout
