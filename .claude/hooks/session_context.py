#!/usr/bin/env python3
"""SessionStart (startup, resume, clear, compact): branch, active task and where it stands in the
loop, open findings for the current diff, the last log lines and the next step."""

from __future__ import annotations

from typing import Any

from _lib import (
    ROOT,
    SERIOUS,
    STATE,
    active_task,
    add_context,
    branch,
    change_hash,
    changed_files,
    is_approved,
    load_task,
    next_ready,
    policy,
    read_event,
    read_json,
    records,
    snapshot,
    task_problem,
)


def next_step(tid: str, task: dict[str, Any]) -> str:
    snap = snapshot(tid)
    red = (read_json(STATE / "red" / f"{tid}.json") or {}).get("snapshot") == (snap or {}).get("id")
    if task.get("status") == "blocked":
        return "the task is BLOCKED; wait for the person."
    if task.get("status") == "done":
        return (
            "the task is done; the person pushes the branch and merges the pull request. If the pull request's CI "
            "fails, run /fix-ci on this branch."
        )
    if not is_approved(tid):
        return f"write or finish the Plan, have the pattern-reviewer check it, then wait for `approve {tid}`."
    if not snap:
        return "spawn the test-writer, then the verifier with `just verify red`."
    if not red:
        return "spawn the verifier with `just verify red`: the new tests must fail first."
    return "write the code until `just verify` passes, run /review, then commit through the gate."


def main() -> None:
    event = read_event()
    lines = [
        "Builder state (from .claude/hooks/session_context.py):",
        f"- Branch {branch()}; {len(changed_files(include_progress=True))} changed file(s) against HEAD.",
    ]
    tid = active_task()
    task = load_task(tid) if tid else None
    problem = task_problem()  # a branch for another task, or a task already committed: say so first
    if tid and task:
        lines.append(f"- Active task {tid}: {task.get('title')} (status {task.get('status')}).")
        open_findings = [
            (name, f)
            for name, r in records(change_hash()).items()
            for f in r.get("findings", [])
            if f.get("severity") in SERIOUS
        ]
        if open_findings:
            lines.append(
                "- Open findings for this diff: "
                + "; ".join(
                    f"{name}: {f.get('file')}:{f.get('line')} {str(f.get('message'))[:80]}"
                    for name, f in open_findings[:5]
                )
            )
        lines.append(f"- Next: {problem or next_step(tid, task)}")
    else:
        ready = next_ready()
        lines.append(
            f"- No active task. Ready next: {', '.join(ready[:4]) or 'none'}. "
            "The person starts one with /implement-task <id>."
        )
        if problem:
            lines.append(f"- {problem}")
    log = ROOT / policy()["paths"]["log"]
    if log.exists():
        tail = [ln for ln in log.read_text(encoding="utf-8").splitlines() if ln.startswith("- ")][-3:]
        lines += ["- Last log lines:", *(f"  {ln}" for ln in tail)]
    if event.get("source") == "compact":
        lines.append("- The context was just compacted: re-read the task file before you continue.")
    add_context("SessionStart", "\n".join(lines))


if __name__ == "__main__":
    main()
