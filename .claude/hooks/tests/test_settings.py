"""Settings the kit relies on that no hook enforces by itself."""

from __future__ import annotations

import json

from conftest import REPO


def test_bash_returns_to_the_project_folder_after_each_command() -> None:
    """Skills and recipes use paths from the repository root; a `cd` left behind broke /review once."""
    settings = json.loads((REPO / ".claude/settings.json").read_text(encoding="utf-8"))
    assert settings["env"]["CLAUDE_BASH_MAINTAIN_PROJECT_WORKING_DIR"] == "1"
