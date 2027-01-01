"""Settings the kit relies on that no hook enforces by itself."""

from __future__ import annotations

import json
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
from conftest import REPO

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from _lib import SANDBOX_STANDINS, matches, parse_front_matter


def test_bash_returns_to_the_project_folder_after_each_command() -> None:
    """Skills and recipes use paths from the repository root; a `cd` left behind broke /review once."""
    settings = json.loads((REPO / ".claude/settings.json").read_text(encoding="utf-8"))
    assert settings["env"]["CLAUDE_BASH_MAINTAIN_PROJECT_WORKING_DIR"] == "1"


def runs(groups: list[dict], matcher: str | None, script: str) -> bool:
    return any(g.get("matcher") == matcher and any(script in json.dumps(h) for h in g["hooks"]) for g in groups)


def test_the_task_switch_and_the_spawn_check_are_wired() -> None:
    """The typed /implement-task switches the task as it expands, and a recorded subagent starts only when its
    record can be filed (test_task_identity.py)."""
    hooks = json.loads((REPO / ".claude/settings.json").read_text(encoding="utf-8"))["hooks"]
    assert runs(hooks["UserPromptExpansion"], "implement-task", "prompt_guard.py")
    assert runs(hooks["PreToolUse"], "Agent", "record.py")


def _settings() -> dict:
    return json.loads((REPO / ".claude/settings.json").read_text(encoding="utf-8"))


# Each hook the gate depends on, as (event, matcher, script). The phase 0 gate found that nothing failed if record.py
# was taken off PostToolUse(Edit|Write|MultiEdit), which notes who changed a test file.
WIRED = [
    ("SessionStart", "startup|resume|clear|compact", "session_context.py"),
    ("UserPromptSubmit", None, "prompt_guard.py"),
    ("UserPromptExpansion", "implement-task", "prompt_guard.py"),
    ("PreToolUse", "Bash", "bash_guard.py"),
    ("PreToolUse", "Bash", "commit_gate.py"),
    ("PreToolUse", "Edit|Write|MultiEdit|NotebookEdit", "edit_guard.py"),
    ("PreToolUse", "SubagentHandback", "record.py"),
    ("PreToolUse", "Agent", "record.py"),
    ("PostToolUse", "Edit|Write|MultiEdit", "format_after_edit.py"),
    ("PostToolUse", "Edit|Write|MultiEdit", "record.py"),
    ("PostToolUse", "Bash", "record.py"),
    ("SubagentStart", "code-reviewer|pattern-reviewer|security-reviewer|verifier", "record.py"),
    ("SubagentStop", "test-writer|code-reviewer|pattern-reviewer|security-reviewer|verifier", "record.py"),
    ("Stop", None, "stop_gate.py"),
]


@pytest.mark.parametrize(("event", "matcher", "script"), WIRED, ids=[f"{e}-{s}-{m}" for e, m, s in WIRED])
def test_each_hook_is_wired(event: str, matcher: str | None, script: str) -> None:
    assert runs(_settings()["hooks"].get(event, []), matcher, script)


def test_the_commit_gate_and_the_verify_record_run_for_their_commands() -> None:
    """Their `if` decides which Bash commands they see: every `git commit`, and every `just verify`."""
    pre = next(g for g in _settings()["hooks"]["PreToolUse"] if g["matcher"] == "Bash")["hooks"]
    assert next(h for h in pre if "commit_gate.py" in json.dumps(h))["if"] == "Bash(git commit *)"
    post = next(g for g in _settings()["hooks"]["PostToolUse"] if g["matcher"] == "Bash")["hooks"]
    assert next(h for h in post if "record.py" in json.dumps(h))["if"] == "Bash(just verify*)"


def _policy() -> dict:
    return tomllib.loads((REPO / ".claude/hooks/policy.toml").read_text(encoding="utf-8"))


def _as_protected(pattern: str) -> str:
    """A guardrail pattern of [paths] as [bash] protected writes it: `x/**` is the folder `x/`, `**/x` the name x."""
    if pattern.endswith("/**"):
        return pattern[: -len("**")]
    return pattern.removeprefix("**/")


def test_every_guardrail_is_protected_from_shell_writes() -> None:
    """The phase 0 gate found ruff.toml and pyrightconfig.json among the guardrails but not in [bash] protected, so a
    shell command could rewrite tests/ruff.toml."""
    policy = _policy()
    missing = {_as_protected(p) for p in policy["paths"]["guardrails"]} - set(policy["bash"]["protected"])
    assert missing == set()


def test_the_sandbox_keeps_every_guardrail_file_that_exists_read_only() -> None:
    """denyWrite is the guard's backstop, so each tracked guardrail file is inside it. The git folder stays writable,
    as the sandbox guards its hooks and config on its own."""
    denied = _settings()["sandbox"]["filesystem"]["denyWrite"]
    tracked = subprocess.run(["git", "ls-files"], cwd=REPO, capture_output=True, text=True, check=True).stdout.split()
    patterns = _policy()["paths"]["guardrails"]
    guarded = [f for f in tracked if matches(f, patterns)]
    assert guarded, "no tracked guardrail file"
    uncovered = [f for f in guarded if not any(f == d or f.startswith(d.rstrip("/") + "/") for d in denied)]
    assert uncovered == []
    assert "docs/progress/tasks" in denied


def test_the_sandbox_keeps_the_core_pyproject_tomls_read_only_and_no_command_leaves_it() -> None:
    """ADR 0028: the root's and each core package's pyproject.toml define green, so a shell command may not write one,
    and the guard tells Claude to ask the person for `uv add` instead. A plugin's isn't listed, so deleting a plugin's
    folder still needs no other edit (section 6). With unsandboxed retries allowed, auto mode's classifier could
    approve running a refused write outside the sandbox, so they are off."""
    sandbox = _settings()["sandbox"]
    core = ["pyproject.toml", "packages/*/pyproject.toml"]
    tracked = subprocess.run(["git", "ls-files", *core], cwd=REPO, capture_output=True, text=True, check=True)
    assert "pyproject.toml" in tracked.stdout.split()
    assert set(tracked.stdout.split()) <= set(sandbox["filesystem"]["denyWrite"])
    assert sandbox["allowUnsandboxedCommands"] is False


def test_the_sandbox_names_no_missing_file_but_its_own_stand_ins() -> None:
    """For a missing path the sandbox puts an empty stand-in there while a command runs, and ruff and pyright would
    read an empty .ruff.toml or pyrightconfig.json as their whole configuration."""
    denied = _settings()["sandbox"]["filesystem"]["denyWrite"]
    missing = [d for d in denied if not (REPO / d).exists() and d not in SANDBOX_STANDINS]
    assert missing == []


def test_the_verifier_can_search_and_runs_each_recipe_alone() -> None:
    meta, body = parse_front_matter((REPO / ".claude/agents/verifier.md").read_text(encoding="utf-8"))
    assert "Grep" in {t.strip() for t in str(meta["tools"]).split(",")}
    assert "no pipe" in body


def test_the_phase_gate_asks_for_the_security_review() -> None:
    skill = (REPO / ".claude/skills/phase-gate/SKILL.md").read_text(encoding="utf-8")
    assert "security-reviewer" in skill
