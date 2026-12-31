#!/usr/bin/env python3
"""UserPromptSubmit and UserPromptExpansion: refuse a prompt that carries a credential, and record what
only a person can say.

`/implement-task <id>` makes <id> the active task. UserPromptExpansion fires when that command, typed by a
person, expands into the skill, and it names the command's arguments; UserPromptSubmit reads the same line
from the prompt, for a Claude Code without UserPromptExpansion. A task that is done can't become active
again. A message with the command anywhere but at its very start is refused: Claude Code then runs neither
the skill nor this switch, and P0-09 began that way and filed its first records under P0-08.
`approve <id>` or `approve phase <n>`, as the whole message, records the person's approval of each written plan,
tied to the plan's current text and files. A message that starts with approve and names a task or a phase in any
other words is refused, since the phase 0 gate found that `approve P1-01, but not P1-02` approved both. Claude can't
produce either: no tool call or subagent fires these events.
"""

from __future__ import annotations

import re
from typing import Any, NoReturn

from _lib import (
    TASK_ID,
    add_context,
    all_tasks,
    block,
    current_basis,
    done_at_head,
    find_secrets,
    load_task,
    next_ready,
    now,
    read_event,
    set_active_task,
    state_path,
    write_json,
)

COMMAND = rf"/implement-task\s+({TASK_ID})\b"
# The command after anything else on its line, or on a later line: Claude Code doesn't run it as a command
MISPLACED = re.compile(rf"(?m)^\W{{0,8}}{COMMAND}")


# The whole message: one task, or one phase, and at most a full stop after it
APPROVE = re.compile(rf"\s*approve\s+(?:(?P<task>{TASK_ID})|phase\s+(?P<phase>\d+(?:\.\d+)?))\s*\.?\s*", re.IGNORECASE)
# A message that starts with approve and names a task or a phase
APPROVES_SOMETHING = re.compile(rf"\s*approve\b.*?({TASK_ID}|\bphase\s+\d)", re.IGNORECASE | re.DOTALL)


def resolve(prompt: str) -> list[str] | None:
    """The tasks an approval names, or None for a message that is no approval."""
    granted = APPROVE.fullmatch(prompt)
    if not granted:
        return None
    if granted["phase"]:
        phase = granted["phase"]
        return [t["id"] for t in all_tasks() if str(t.get("phase")) == phase and t.get("status") == "planned"]
    return [granted["task"].upper()]


def start_task(tid: str) -> tuple[bool, str]:
    """Make tid the active task: whether it is now, and what to tell Claude or the person."""
    task = load_task(tid)
    if not task:
        return False, f"There is no task {tid} in docs/progress/tasks/."
    if task.get("status") == "done" or done_at_head(tid):
        ready = next_ready()
        hint = f" Ready next: {', '.join(ready[:4])}." if ready else ""
        return False, f"{tid} is done, so it can't be the active task again.{hint}"
    set_active_task(tid)
    waiting = [d for d in task.get("depends", []) if (load_task(d) or {}).get("status") != "done"]
    note = f" Its dependencies aren't done ({', '.join(waiting)}): stop and tell the person." if waiting else ""
    return True, f"Active task: {tid}.{note}"


def on_expansion(event: dict[str, Any]) -> NoReturn:
    """UserPromptExpansion of /implement-task: the arguments as Claude Code read them."""
    named = re.match(rf"\s*({TASK_ID})\b", str(event.get("command_args") or ""))
    if not named:
        block("Name the task after the command, such as /implement-task P1-03.")
    started, message = start_task(named[1])
    if not started:
        block(message)
    add_context("UserPromptExpansion", message)


def main() -> None:
    event = read_event()
    if event.get("hook_event_name") == "UserPromptExpansion":
        on_expansion(event)
    prompt = event.get("prompt") or ""
    if hits := find_secrets(prompt):
        block(
            f"Your prompt looks like it contains a credential ({', '.join(hits)}), so it was not sent. "
            "Remove it and refer to the secret by name, such as secret://shop-admin-password."
        )
    notes = []
    if start := re.match(rf"\s*{COMMAND}", prompt):
        started, message = start_task(start[1])
        if not started and load_task(start[1]):
            block(message)  # a task that is done: the skill would start it again
        notes.append(message)
    elif misplaced := MISPLACED.search(prompt):
        tid = misplaced[1]
        block(
            f"Start the message with /implement-task {tid} itself, with no text, quote, code fence or invisible "
            f"character before it: only then does Claude Code run the skill and make {tid} the active task. "
            "This message was not sent."
        )
    approved = resolve(prompt)
    if approved is None and APPROVES_SOMETHING.match(prompt):
        block(
            "Type `approve <id>` or `approve phase <n>` as the whole message, with nothing else in it: other words "
            "beside an approval, such as `but not P1-02`, would approve what they name too. This message was not sent."
        )
    if approved is not None:
        for tid in approved:
            basis = current_basis(tid)
            if not basis:
                notes.append(f"{tid} has no written plan to approve yet.")
                continue
            write_json(
                state_path("approvals", f"{tid}.json"),
                {
                    "task": tid,
                    "basis": basis,
                    "at": now(),
                    "by": "a person, in a prompt",
                },
            )
            notes.append(
                f"The person approved {tid}'s plan. Set its status to approved and continue with "
                "step 4 of /implement-task. Editing the plan or its files again voids the approval."
            )
    if notes:
        add_context("UserPromptSubmit", "\n".join(notes))


if __name__ == "__main__":
    main()
