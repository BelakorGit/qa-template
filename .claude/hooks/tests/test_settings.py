"""Settings the kit relies on that no hook enforces by itself."""

from __future__ import annotations

import json

from conftest import REPO


def test_bash_returns_to_the_project_folder_after_each_command() -> None:
    """Skills and recipes use paths from the repository root; a `cd` left behind broke /review once."""
    settings = json.loads((REPO / ".claude/settings.json").read_text(encoding="utf-8"))
    assert settings["env"]["CLAUDE_BASH_MAINTAIN_PROJECT_WORKING_DIR"] == "1"


def runs(groups: list[dict], matcher: str, script: str) -> bool:
    return any(g.get("matcher") == matcher and any(script in json.dumps(h) for h in g["hooks"]) for g in groups)


def test_the_task_switch_and_the_spawn_check_are_wired() -> None:
    """The typed /implement-task switches the task as it expands, and a recorded subagent starts only when its
    record can be filed (test_task_identity.py)."""
    hooks = json.loads((REPO / ".claude/settings.json").read_text(encoding="utf-8"))["hooks"]
    assert runs(hooks["UserPromptExpansion"], "implement-task", "prompt_guard.py")
    assert runs(hooks["PreToolUse"], "Agent", "record.py")
