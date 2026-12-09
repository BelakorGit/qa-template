#!/usr/bin/env python3
"""UserPromptSubmit: refuse a prompt that carries a credential, and record what only a person can say.

`/implement-task <id>` makes <id> the active task. `approve <id> [<id> ...]` or `approve phase <n>`
records the person's approval of each written plan, tied to the plan's current text and files.
Claude can't produce either: no tool call or subagent fires UserPromptSubmit.
"""

from __future__ import annotations

import re

from _lib import (
    TASK_ID,
    add_context,
    all_tasks,
    block,
    current_basis,
    find_secrets,
    load_task,
    now,
    read_event,
    set_active_task,
    state_path,
    write_json,
)


def resolve(text: str) -> list[str]:
    phase = re.match(r"\s*phase\s+(\d+(?:\.\d+)?)\b", text, re.IGNORECASE)
    if phase:
        return [t["id"] for t in all_tasks() if str(t.get("phase")) == phase[1] and t.get("status") == "planned"]
    return re.findall(TASK_ID, text)


def main() -> None:
    prompt = read_event().get("prompt") or ""
    if hits := find_secrets(prompt):
        block(
            f"Your prompt looks like it contains a credential ({', '.join(hits)}), so it was not sent. "
            "Remove it and refer to the secret by name, such as secret://shop-admin-password."
        )
    notes = []
    if start := re.match(rf"\s*/implement-task\s+({TASK_ID})\b", prompt):
        tid = start[1]
        task = load_task(tid)
        if not task:
            notes.append(f"There is no task {tid} in docs/progress/tasks/.")
        else:
            set_active_task(tid)
            waiting = [d for d in task.get("depends", []) if (load_task(d) or {}).get("status") != "done"]
            notes.append(
                f"Active task: {tid}."
                + (
                    f" Its dependencies aren't done ({', '.join(waiting)}): stop and tell the person."
                    if waiting
                    else ""
                )
            )
    if granted := re.match(r"\s*approve\s+(.+)", prompt, re.IGNORECASE | re.DOTALL):
        for tid in resolve(granted[1]):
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
