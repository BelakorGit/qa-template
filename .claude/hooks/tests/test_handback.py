"""Background subagents hand their record back through the SubagentHandback tool, not as text.

record.py reads it at PreToolUse(SubagentHandback) and denies a bad one, so the subagent sends it
again. Without this, no record or test snapshot was stored and `just verify red` always failed.
"""

from __future__ import annotations

import json

from conftest import PASS, TEST, Repo, decision, git

FINDING = {"severity": "major", "file": "a.py", "line": 1, "rule": "§8", "message": "x"}


def test_a_handed_back_record_is_stored(repo: Repo) -> None:
    assert repo.handback("pattern-reviewer", json.dumps(PASS)) == {}
    stored = list((repo.root / ".claude/state/records").glob("*/pattern-reviewer.json"))
    assert len(stored) == 1
    assert json.loads(stored[0].read_text())["verdict"] == "pass"


def test_a_fenced_record_with_prose_around_it_is_accepted(repo: Repo) -> None:
    message = "Review done.\n```json\n" + json.dumps(PASS) + "\n```"
    assert repo.handback("code-reviewer", message) == {}
    assert list((repo.root / ".claude/state/records").glob("*/code-reviewer.json"))


def test_an_invalid_hand_back_is_denied_so_the_subagent_resends(repo: Repo) -> None:
    out = repo.handback("code-reviewer", "All good!")
    assert decision(out) == "deny"
    assert "no JSON object found" in out["hookSpecificOutput"]["permissionDecisionReason"]
    out = repo.handback("code-reviewer", json.dumps({"verdict": "pass", "summary": "ok", "findings": [FINDING]}))
    assert decision(out) == "deny"
    assert "verdict says pass" in out["hookSpecificOutput"]["permissionDecisionReason"]
    assert not (repo.root / ".claude/state/records").exists()


def test_other_agents_hand_back_freely(repo: Repo) -> None:
    assert repo.handback("Explore", "Found three files.") == {}
    assert repo.handback("", "side question answer") == {}
    assert not (repo.root / ".claude/state/records").exists()


def test_subagent_stop_after_a_hand_back_is_quiet(repo: Repo) -> None:
    repo.handback("verifier", json.dumps(PASS), agent_id="v1")
    assert repo.handback_stop("verifier", agent_id="v1") == {}
    assert not (repo.root / ".claude/state/handbacks/v1").exists()


def test_subagent_stop_without_any_record_still_blocks(repo: Repo) -> None:
    repo.handback("verifier", json.dumps(PASS), agent_id="v1")
    out = repo.handback_stop("verifier", agent_id="v2")
    assert out["decision"] == "block"
    assert "no JSON object found" in out["reason"]


def test_red_passes_when_the_test_writer_hands_back(repo: Repo) -> None:
    """The P0.0-03 dry-run failure: the test snapshot exists, so `just verify red` records red."""
    repo.prompt("/implement-task P1-01")
    repo.plan()
    repo.prompt("approve P1-01")
    repo.write("tests/test_calc.py", TEST)
    record = {**PASS, "tests": ["tests/test_calc.py::test_add"]}
    assert repo.handback("test-writer", json.dumps(record), agent_id="tw") == {}
    assert repo.handback_stop("test-writer", agent_id="tw") == {}
    assert (repo.root / ".claude/state/snapshots/P1-01.json").exists()
    repo.verify("red")
    assert (repo.root / ".claude/state/red/P1-01.json").exists()


def test_the_snapshot_claims_only_test_files(repo: Repo) -> None:
    """A helper the main session writes next to the tests stays its own to edit."""
    repo.prompt("/implement-task P1-01")
    repo.plan()
    repo.prompt("approve P1-01")
    repo.write("tests/rules.py", "LIMIT = 3\n")
    repo.write("tests/test_calc.py", TEST)
    assert repo.handback("test-writer", json.dumps(PASS), agent_id="tw") == {}
    snap = json.loads((repo.root / ".claude/state/snapshots/P1-01.json").read_text())
    assert sorted(snap["files"]) == ["tests/test_calc.py"]
    assert decision(repo.edit("tests/rules.py", "LIMIT = 4\n")) is None
    assert decision(repo.edit("tests/test_calc.py", TEST + "# more\n")) == "deny"


def test_the_snapshot_keeps_new_tests_and_tests_the_test_writer_touched(repo: Repo) -> None:
    """Only an existing test that the main session alone changed with Edit or Write stays out."""
    for name in ("test_old", "test_both"):
        repo.write(f"tests/{name}.py", f"def {name}():\n    assert True\n")
    git(repo.root, "add", "-A")
    git(repo.root, "commit", "-qm", "existing tests")
    repo.prompt("/implement-task P1-01")
    repo.plan()
    repo.prompt("approve P1-01")
    for name in ("test_old", "test_both"):  # the main session changes both existing tests
        repo.write(f"tests/{name}.py", f"def {name}():\n    assert True, 'main'\n")
        repo.edited(f"tests/{name}.py")
    repo.write("tests/test_both.py", "def test_both():\n    assert True, 'test-writer'\n")
    repo.edited("tests/test_both.py", agent="test-writer")
    repo.write("tests/test_new.py", "def test_new():\n    assert False\n")  # new, even if the main session wrote it
    repo.edited("tests/test_new.py")
    repo.write("tests/test_shell.py", "def test_shell():\n    assert False\n")  # new, through a shell command
    repo.write("tests/test_calc.py", TEST)
    repo.edited("tests/test_calc.py", agent="test-writer")
    assert repo.handback("test-writer", json.dumps(PASS), agent_id="tw") == {}
    snap = json.loads((repo.root / ".claude/state/snapshots/P1-01.json").read_text())
    assert sorted(snap["files"]) == [
        "tests/test_both.py",
        "tests/test_calc.py",
        "tests/test_new.py",
        "tests/test_shell.py",
    ]
    assert decision(repo.edit("tests/test_old.py", "def test_old():\n    assert True, 'again'\n")) is None
    assert decision(repo.edit("tests/test_both.py", "def test_both():\n    assert True\n")) == "deny"


def _spawn(repo: Repo, agent: str) -> dict:
    """PreToolUse(Agent): the main session starts a subagent; Claude Code sends SubagentStart after it."""
    return repo.hook(
        "record.py",
        {
            "hook_event_name": "PreToolUse",
            "tool_name": "Agent",
            "tool_input": {"subagent_type": agent, "description": "Review", "prompt": "Review the diff."},
        },
    )


def _reviews(repo: Repo) -> list:
    return list((repo.root / ".claude/state/records").glob("*/code-reviewer.json"))


def test_a_review_is_filed_only_for_the_diff_it_started_on(repo: Repo) -> None:
    """The phase 0 gate: a review was filed under the diff at hand-back, so code changed while a reviewer ran got
    that reviewer's pass."""
    repo.start("code-reviewer", "r1")
    repo.write("pkg/calc.py", "def add(a, b):\n    return a + b\n")

    out = repo.handback("code-reviewer", json.dumps(PASS), agent_id="r1", started=False)

    assert "the diff changed while it ran" in out.get("systemMessage", "")
    assert _reviews(repo) == []
    assert repo.handback("code-reviewer", json.dumps(PASS), agent_id="r2") == {}
    assert len(_reviews(repo)) == 1


def test_a_resumed_reviewer_keeps_the_diff_it_first_started_on(repo: Repo) -> None:
    """SubagentStart fires again when a subagent resumes; the diff it first saw still counts."""
    repo.start("code-reviewer", "r1")
    repo.write("pkg/calc.py", "def add(a, b):\n    return a + b\n")
    repo.start("code-reviewer", "r1")

    out = repo.subagent("code-reviewer", PASS, agent_id="r1", started=False)

    assert "the diff changed while it ran" in out.get("systemMessage", "")
    assert _reviews(repo) == []


def test_without_subagent_start_the_diff_at_the_spawn_counts(repo: Repo) -> None:
    """A Claude Code that sends no SubagentStart: the diff when the main session started the reviewer counts."""
    _spawn(repo, "code-reviewer")
    assert repo.handback("code-reviewer", json.dumps(PASS), agent_id="r1", started=False) == {}
    assert len(_reviews(repo)) == 1

    _spawn(repo, "code-reviewer")
    repo.write("pkg/calc.py", "def add(a, b):\n    return a + b\n")
    out = repo.handback("code-reviewer", json.dumps(PASS), agent_id="r2", started=False)
    assert "the diff changed while it ran" in out.get("systemMessage", "")


def test_a_review_nothing_saw_start_is_not_filed(repo: Repo) -> None:
    out = repo.handback("code-reviewer", json.dumps(PASS), agent_id="r1", started=False)

    assert "nothing noted the diff it started on" in out.get("systemMessage", "")
    assert _reviews(repo) == []


def test_the_test_writer_files_under_the_diff_it_made(repo: Repo) -> None:
    """Writing tests changes the diff: that is the test-writer's job, so its record isn't held to its start."""
    repo.prompt("/implement-task P1-01")
    repo.plan()
    repo.prompt("approve P1-01")
    repo.start("test-writer", "tw")
    repo.write("tests/test_calc.py", TEST)

    assert repo.handback("test-writer", json.dumps(PASS), agent_id="tw", started=False) == {}
    assert (repo.root / ".claude/state/snapshots/P1-01.json").exists()
