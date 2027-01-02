"""A throwaway git repository with the builder kit, one task and a seed commit, plus helpers that
feed the hooks the same JSON Claude Code sends them."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[3]
PLACEHOLDER = "_Written by Claude before any code; a person approves it by typing `approve P1-01`._"

TASK = f"""---
id: P1-01
phase: 1
title: Add numbers
status: todo
depends: []
sections: ["§8"]
files: ["pkg/**"]
---
## Goal
add() returns the sum.

## Acceptance checks
- [ ] `uv run pytest tests/test_calc.py` passes

## Plan
{PLACEHOLDER}

## Log
"""

TEST = "def test_add():\n    from pkg.calc import add\n\n    assert add(2, 3) == 5\n    assert add(-1, 1) == 0\n"


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True).stdout


def decision(out: dict[str, Any]) -> str | None:
    return out.get("hookSpecificOutput", {}).get("permissionDecision")


def reason(out: dict[str, Any]) -> str:
    return out.get("hookSpecificOutput", {}).get("permissionDecisionReason", "")


class Repo:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.stdout = ""

    def hook(self, script: str, event: dict[str, Any], *args: str, **extra_env: str) -> dict[str, Any]:
        env = {
            # The devcontainer points this at its own tools; a throwaway repository has its own .venv or none.
            **{k: v for k, v in os.environ.items() if k != "UV_PROJECT_ENVIRONMENT"},
            "CLAUDE_PROJECT_DIR": str(self.root),
            "PYTHONDONTWRITEBYTECODE": "1",
            "QA_BUILDER_PYTEST": f"{sys.executable} -m pytest -p no:qakit",
            "QA_BUILDER_SKIP_TOOLS": "ruff,pyright",
            **extra_env,
        }
        res = subprocess.run(
            [sys.executable, str(self.root / ".claude" / "hooks" / script), *args],
            input=json.dumps(event),
            capture_output=True,
            check=False,
            text=True,
            env=env,
            cwd=self.root,
        )
        assert res.returncode in (0, 1), res.stderr
        # A hook that crashes exits 1 too, and Claude Code then blocks the tool (onFailure), so an allowed case
        # passes only if the hook ran to its end (the seventh round's patch crashed on an unclosed backquote)
        assert "Traceback" not in res.stderr, res.stderr
        self.stdout = res.stdout
        lines = [ln for ln in res.stdout.splitlines() if ln.startswith("{")]
        return json.loads(lines[-1]) if lines else {}

    def write(self, path: str, text: str) -> None:
        full = self.root / path
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text(text)

    def read(self, path: str) -> str:
        return (self.root / path).read_text()

    def prompt(self, text: str) -> dict[str, Any]:
        return self.hook("prompt_guard.py", {"hook_event_name": "UserPromptSubmit", "prompt": text})

    def bash(self, command: str, agent: str = "") -> dict[str, Any]:
        event: dict[str, Any] = {
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
            "tool_input": {"command": command},
        }
        if agent:
            event["agent_type"] = agent
        return self.hook("bash_guard.py", event)

    def edit(self, path: str, content: str, agent: str = "") -> dict[str, Any]:
        event: dict[str, Any] = {
            "hook_event_name": "PreToolUse",
            "tool_name": "Write",
            "tool_input": {"file_path": str(self.root / path), "content": content},
        }
        if agent:
            event["agent_type"] = agent
        return self.hook("edit_guard.py", event)

    def edited(self, path: str, agent: str = "") -> dict[str, Any]:
        """PostToolUse after a Write went through: record.py notes who changed a test file."""
        event: dict[str, Any] = {
            "hook_event_name": "PostToolUse",
            "tool_name": "Write",
            "tool_input": {"file_path": str(self.root / path)},
            "tool_response": {},
        }
        if agent:
            event["agent_type"] = agent
        return self.hook("record.py", event)

    def plan(self, text: str = "Change pkg/calc.py only; tests/test_calc.py proves it.") -> None:
        path = "docs/progress/tasks/P1-01.md"
        self.write(path, self.read(path).replace(PLACEHOLDER, text))

    def start(self, agent: str, agent_id: str) -> dict[str, Any]:
        """SubagentStart, which Claude Code sends before a subagent's first turn: record.py notes the diff it starts
        on, and files a reviewer's record only for that diff."""
        return self.hook("record.py", {"hook_event_name": "SubagentStart", "agent_id": agent_id, "agent_type": agent})

    def subagent(
        self,
        agent: str,
        record: dict[str, Any],
        active: bool = False,
        agent_id: str = "sub-1",
        started: bool = True,
    ) -> dict[str, Any]:
        """A subagent that starts on the current diff and returns its record as text, at SubagentStop."""
        if started:
            self.start(agent, agent_id)
        message = "Done.\n```json\n" + json.dumps(record) + "\n```"
        return self.hook(
            "record.py",
            {
                "hook_event_name": "SubagentStop",
                "agent_id": agent_id,
                "agent_type": agent,
                "last_assistant_message": message,
                "stop_hook_active": active,
            },
        )

    def handback(self, agent: str, message: str, agent_id: str = "agent-1", started: bool = True) -> dict[str, Any]:
        """A background subagent, started on the current diff, handing its report back through SubagentHandback."""
        if started:
            self.start(agent, agent_id)
        return self.hook(
            "record.py",
            {
                "hook_event_name": "PreToolUse",
                "tool_name": "SubagentHandback",
                "tool_input": {"message": message},
                "agent_id": agent_id,
                "agent_type": agent,
            },
        )

    def handback_stop(self, agent: str, agent_id: str = "agent-1", text: str = "") -> dict[str, Any]:
        """SubagentStop after a hand-back: the report is not in last_assistant_message."""
        return self.hook(
            "record.py",
            {
                "hook_event_name": "SubagentStop",
                "agent_id": agent_id,
                "agent_type": agent,
                "last_assistant_message": text,
                "stop_hook_active": False,
            },
        )

    def verify(self, mode: str = "") -> dict[str, Any]:
        """Run `just verify [red]` the way the recipe does, then hand its output to record.py."""
        self.hook("checks.py", {}, "verify", mode or "green")
        command = f"just verify {mode}".strip()
        return self.hook(
            "record.py",
            {
                "hook_event_name": "PostToolUse",
                "tool_name": "Bash",
                "tool_input": {"command": command},
                "tool_response": {"stdout": self.stdout},
            },
        )

    def gate(self, command: str) -> dict[str, Any]:
        return self.hook(
            "commit_gate.py",
            {
                "hook_event_name": "PreToolUse",
                "tool_name": "Bash",
                "tool_input": {"command": command},
            },
        )


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    root = tmp_path / "repo"
    shutil.copytree(
        REPO / ".claude",
        root / ".claude",
        ignore=shutil.ignore_patterns("state", "__pycache__", "tests"),
    )
    r = Repo(root)
    r.write(".gitignore", ".claude/state/\n__pycache__/\n")
    r.write("docs/progress/tasks/P1-01.md", TASK)
    r.write("docs/progress/LOG.md", "# Log\n")
    r.write("docs/progress/PLAN.md", "P1-01\n")
    r.write("pkg/__init__.py", "")
    r.write("pkg/calc.py", "def add(a, b):\n    return 0\n")
    r.write("CLAUDE.md", "# Builder notes\n")
    git(root, "init", "-q", "-b", "work")
    git(root, "config", "user.email", "test@example.com")
    git(root, "config", "user.name", "Test")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "seed")
    return r


PASS = {"verdict": "pass", "summary": "Looks right.", "findings": []}


@pytest.fixture
def ready(repo: Repo) -> Repo:
    """A task that has been through the whole loop and is one `git commit` away from done."""
    repo.prompt("/implement-task P1-01")
    repo.plan()
    repo.prompt("approve P1-01")
    repo.write("tests/test_calc.py", TEST)
    repo.subagent("test-writer", {**PASS, "tests": ["tests/test_calc.py::test_add"]})
    repo.verify("red")
    repo.write("pkg/calc.py", "def add(a, b):\n    return a + b\n")
    repo.verify()
    repo.subagent("code-reviewer", PASS)
    repo.subagent("pattern-reviewer", PASS)
    repo.write("docs/progress/LOG.md", "# Log\n- P1-01 add numbers\n")
    git(repo.root, "add", "-A")
    return repo
