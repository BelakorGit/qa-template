#!/usr/bin/env python3
"""PreToolUse(Edit|Write|MultiEdit|NotebookEdit).

Reviewers never edit; the test-writer writes only tests; guardrail files and green-defining
pyproject tables ask a person; nothing outside docs/progress changes before the active task's plan
is approved; the main session can't edit the test-writer's tests; paths outside the task's files
ask; section 8 bans are refused in test and SUT code; only a person's approval marks a plan approved.
Scratch files in the temp folder, outside the repository, are left to Claude Code's own permissions,
so Claude can try things out before a plan is approved, as Bash already could.
"""

from __future__ import annotations

import re
import tempfile
import tomllib
from pathlib import Path
from typing import Any

from _lib import (
    ROOT,
    active_task,
    approval,
    approval_basis,
    decide,
    is_approved,
    is_progress,
    is_test_path,
    load_task,
    matches,
    parse_front_matter,
    policy,
    read_event,
    rel,
    snapshot,
)


def apply_edits(text: str, edits: list[dict[str, Any]]) -> str:
    for edit in edits:
        old, new = edit.get("old_string", ""), edit.get("new_string", "")
        text = text.replace(old, new) if edit.get("replace_all") else text.replace(old, new, 1)
    return text


def new_text(tool: str, tool_input: dict[str, Any], old: str | None) -> str | None:
    if tool == "Write":
        return tool_input.get("content", "")
    if tool == "Edit":
        return apply_edits(old or "", [tool_input])
    if tool == "MultiEdit":
        return apply_edits(old or "", tool_input.get("edits", []))
    return None


def green_tables_changed(path: str, old: str | None, new: str) -> list[str]:
    """The tables that define green and that this edit of a pyproject.toml changes.

    The root's file has several; one further down has only its pytest table, which pytest would
    prefer to the root's for the tests under it (ADR 0024).
    """
    rules = policy()["paths"]
    tables = rules["green_tables"] if path == "pyproject.toml" else rules["nested_green_tables"]
    try:
        before, after = tomllib.loads(old or ""), tomllib.loads(new)
    except tomllib.TOMLDecodeError:
        return [f"({path} would no longer parse)"]

    def table(doc: dict[str, Any], dotted: str) -> Any:
        for key in dotted.split("."):
            doc = doc.get(key, {}) if isinstance(doc, dict) else {}
        return doc

    return [t for t in tables if table(before, t) != table(after, t)]


def task_file_rules(path: str, old: str | None, new: str | None) -> tuple[str, str] | None:
    tasks_dir = policy()["paths"]["tasks_dir"] + "/"
    if new is None or not path.startswith(tasks_dir):
        return None
    before, _ = parse_front_matter(old or "")
    after, _ = parse_front_matter(new)
    if after.get("status") == "approved" and before.get("status") != "approved":
        tid = after.get("id") or Path(path).stem
        granted = approval(tid)
        if not granted or granted.get("basis") != approval_basis(new):
            return "deny", (
                f"Only a person approves a plan: they read it and type `approve {tid}`. "
                "Leave the status as planned until then."
            )
    return None


def is_scratch(path: str) -> bool:
    """An absolute path here lies outside the repository (rel() keeps those absolute)."""
    if not Path(path).is_absolute():
        return False
    resolved = Path(path).resolve()
    temps = {Path(tempfile.gettempdir()).resolve(), Path("/tmp").resolve()}
    return any(resolved.is_relative_to(t) for t in temps)


def check(event: dict[str, Any]) -> tuple[str, str] | None:
    tool = event.get("tool_name", "")
    tool_input = event.get("tool_input") or {}
    agent = event.get("agent_type") or ""
    raw = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
    if not raw:
        return None
    path = rel(raw)
    rules = policy()
    full = ROOT / path
    old = full.read_text(encoding="utf-8") if full.is_file() else None
    new = new_text(tool, tool_input, old)

    if agent in rules["agents"]["readonly"]:
        return "deny", f"{agent} reviews and never edits."
    is_test = is_test_path(path)
    if agent == rules["agents"]["test_writer"] and not is_test:
        return (
            "deny",
            f"The test-writer writes only test files, and {path} is not one (policy.toml [paths] tests).",
        )
    if is_scratch(path):
        return None
    if is_progress(path):
        return task_file_rules(path, old, new)
    if matches(path, rules["paths"]["guardrails"]):
        return (
            "ask",
            f"{path} is a guardrail file: it defines how work is checked. A person approves this edit.",
        )
    if Path(path).name == "pyproject.toml" and new is not None and (tables := green_tables_changed(path, old, new)):
        return (
            "ask",
            f"This edit changes {', '.join(tables)} in {path}, which define green. A person approves it.",
        )

    tid = active_task()
    if not tid:
        return "ask", (
            "No task is active, so this edit belongs to no task. The person starts one with "
            "/implement-task <id>; allow this only for an untracked change."
        )
    if not is_approved(tid):
        return "deny", (
            f"{tid}'s plan isn't approved yet. Write it in the task file's Plan section and wait "
            f"for the person to type `approve {tid}`. A plan edited after approval needs approving again."
        )
    snap = snapshot(tid) or {}
    if is_test and not agent and path in snap.get("files", {}):
        return (
            "deny",
            f"The test-writer wrote {path}. Don't edit it: send it back to the test-writer with the reason.",
        )
    scope = (load_task(tid) or {}).get("files") or []
    if scope and not is_test and not matches(path, scope):
        return (
            "ask",
            f"{path} is outside {tid}'s files ({', '.join(scope)}). Allow it only if the task really needs it.",
        )
    if new is not None and path.endswith(".py") and matches(path, rules["bans_scope"]["paths"]):
        before = set((old or "").splitlines())
        for line in (line for line in new.splitlines() if line not in before):
            for ban in rules["bans"]:
                if re.search(ban["regex"], line) and not (ban.get("unless") and re.search(ban["unless"], line)):
                    return "deny", ban["why"]
    return None


if __name__ == "__main__":
    verdict = check(read_event())
    if verdict:
        decide(*verdict)
