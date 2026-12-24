"""Background subagents hand their record back through the SubagentHandback tool, not as text.

record.py reads it at PreToolUse(SubagentHandback) and denies a bad one, so the subagent sends it
again. Without this, no record or test snapshot was stored and `just verify red` always failed.
"""

from __future__ import annotations

import json

from conftest import PASS, TEST, Repo, decision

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
