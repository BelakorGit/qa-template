#!/usr/bin/env python3
"""Stop: before Claude finishes, changed Python passes the fast checks and no added line holds a
credential. After [stop] max_blocks blocks in a row, the active task is marked BLOCKED instead of looping.
A task already marked blocked has stopped on purpose; a turn that ends while a subagent works in the
background, or while the plan waits for a person's approval, is a pause, not the end of the work. In
all three, only the credential scan applies."""

from __future__ import annotations

import re

from _lib import (
    active_task,
    added_text,
    block,
    changed_files,
    emit,
    find_secrets,
    is_approved,
    load_task,
    now,
    policy,
    read_event,
    state_path,
    task_path,
)
from checks import static


def mark_blocked(tid: str, problems: list[str]) -> None:
    path = task_path(tid)
    if not path.exists():
        return
    text = re.sub(
        r"^status:.*$",
        "status: blocked",
        path.read_text(encoding="utf-8"),
        count=1,
        flags=re.MULTILINE,
    )
    note = f"- {now()} BLOCKED by the stop gate after repeated failures: " + "; ".join(
        p.splitlines()[0][:120] for p in problems[:3]
    )
    text = text.rstrip() + ("\n" if "\n## Log" in text else "\n\n## Log\n") + note + "\n"
    path.write_text(text, encoding="utf-8")


def main() -> None:
    event = read_event()
    counter = state_path("stop_blocks")
    count = int(counter.read_text() or 0) if counter.exists() and event.get("stop_hook_active") else 0
    task = load_task(tid) if (tid := active_task()) else None
    blocked = bool(task) and str(task.get("status", "")).strip() == "blocked"
    waiting = any(t.get("type") == "subagent" for t in event.get("background_tasks") or [])
    # Before a person approves the plan, the edit guard refuses code edits: nothing to fix yet.
    unapproved = bool(task) and not blocked and not is_approved(tid or "")
    problems = [] if blocked or waiting or unapproved else static(changed_files())
    if hits := find_secrets(added_text(), generic=False):
        problems.append(f"Added lines look like credentials ({', '.join(hits)}); remove them.")
    if not problems:
        counter.write_text("0")
        return
    count += 1
    if count > policy()["stop"]["max_blocks"]:
        counter.write_text("0")
        if tid and not blocked:
            mark_blocked(tid, problems)
        emit(
            {
                "systemMessage": f"The stop gate gave up after {count - 1} attempts; "
                f"{tid or 'the work'} is marked BLOCKED in its task file."
            }
        )
    counter.write_text(str(count))
    block("Before you stop, fix these, or mark the task BLOCKED with what you tried:\n- " + "\n- ".join(problems))


if __name__ == "__main__":
    main()
