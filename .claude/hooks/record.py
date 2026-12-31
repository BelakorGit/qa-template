#!/usr/bin/env python3
"""Records that the commit gate reads.

Subagent records: validate the subagent's JSON record against .claude/schemas/record.schema.json and
store it with the hash of the current diff; for the test-writer, snapshot the tests it wrote. A
subagent that runs in the background hands its report back through the SubagentHandback tool, so
PreToolUse(SubagentHandback) reads `tool_input.message` and denies an invalid record (Claude Code
asks the subagent to send it again). A subagent that returns text is read at SubagentStop from
`last_assistant_message`.
PostToolUse(Bash, `just verify`): store the script's own VERIFY-RESULT, so no model can claim a
green run. PostToolUse fires only when the command succeeded.
PostToolUse(Edit|Write|MultiEdit): note who changed a test file, so the test-writer's snapshot can
leave out an existing test that only the main session changed.
PreToolUse(Agent): refuse to start one of the recorded subagents while nothing may be filed under the
active task (_lib.task_problem): the branch names another task, or the active one is done. Nothing is
filed then either, whichever way a record arrives.
SubagentStart, and PreToolUse(Agent) before it: note the diff a reviewer or the verifier starts on. Its record is
filed only if the diff is still the same when it hands back, since the phase 0 gate found that a review was filed
under the diff at hand-back, so code changed while a reviewer ran got that reviewer's pass.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, NoReturn

from _lib import (
    KIT,
    SERIOUS,
    STATE,
    active_task,
    block,
    change_hash,
    changed_files,
    decide,
    emit,
    file_at,
    is_test_file,
    now,
    policy,
    read_event,
    read_json,
    rel,
    save_record,
    snapshot,
    snapshot_tests,
    state_path,
    task_problem,
    write_json,
)

EDIT_TOOLS = {"Edit", "Write", "MultiEdit"}
SPAWN_TOOL = "Agent"

TYPES = {"object": dict, "array": list, "string": str, "integer": int}
VERIFY_COMMAND = re.compile(r"just\s+verify(\s+(green|red))?")


def extract_json(text: str) -> Any:
    candidates = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)[::-1]
    if "{" in text:
        candidates.append(text[text.find("{") : text.rfind("}") + 1])
    for candidate in candidates:
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            continue
    return None


def validate(data: Any, schema: dict[str, Any], where: str = "$") -> list[str]:
    if "enum" in schema and data not in schema["enum"]:
        return [f"{where} must be one of {schema['enum']}"]
    kind = schema.get("type")
    if kind and (not isinstance(data, TYPES[kind]) or (kind == "integer" and isinstance(data, bool))):
        return [f"{where} must be a {kind}"]
    errors: list[str] = []
    if kind == "object":
        errors += [f"{where}.{key} is required" for key in schema.get("required", []) if key not in data]
        props = schema.get("properties", {})
        for key, value in data.items():
            if key in props:
                errors += validate(value, props[key], f"{where}.{key}")
            elif schema.get("additionalProperties") is False:
                errors.append(f"{where}.{key} is not allowed")
    elif kind == "array":
        for i, item in enumerate(data):
            errors += validate(item, schema.get("items", {}), f"{where}[{i}]")
    elif kind == "string" and len(data) > schema.get("maxLength", len(data)):
        errors.append(f"{where} is longer than {schema['maxLength']} characters")
    elif kind == "integer" and data < schema.get("minimum", data):
        errors.append(f"{where} is below {schema['minimum']}")
    return errors


def consistency(record: dict[str, Any]) -> list[str]:
    serious = [f for f in record.get("findings", []) if f.get("severity") in SERIOUS]
    if record["verdict"] in ("pass", "pass_with_minors") and serious:
        return ["the verdict says pass, but blocker or major findings are listed"]
    if record["verdict"] == "pass" and record.get("findings"):
        return ["a pass lists no findings; use pass_with_minors for minor ones"]
    if record["verdict"] == "changes_requested" and not serious:
        return ["changes_requested needs at least one blocker or major finding"]
    return []


def check(agent: str, text: str) -> tuple[Any, list[str]]:
    schema = json.loads((KIT / "schemas" / "record.schema.json").read_text(encoding="utf-8"))
    data = extract_json(text)
    if data is None:
        return None, ["no JSON object found"]
    return data, validate(data, schema) or consistency(data)


def editors(tid: str) -> dict[str, list[str]]:
    return read_json(STATE / "editors" / f"{tid}.json", {}) or {}


def main_session_only(tid: str, path: str) -> bool:
    """An existing test file that only the main session changed, with Edit or Write: a change the plan
    allowed, such as one argument in a test that starts pytest. The commit gate still checks it
    against HEAD for lost assertions, removed tests and new skips. A new test file, or one changed
    any other way, stays the test-writer's and must be shown failing first."""
    return editors(tid).get(path) == ["main"] and file_at("HEAD", path) is not None


def start_marker(event: dict[str, Any]) -> Path:
    """Where the diff a subagent started on is kept, by its id. The id is read without an `agent-` in front, as the
    hooks' documentation shows it both ways."""
    agent_id = str(event.get("agent_id") or "unknown").removeprefix("agent-")
    return state_path("starts", f"{agent_id}.json")


def spawn_marker(agent: str) -> Path:
    return state_path("spawns", f"{agent}.json")


def started_on(agent: str, event: dict[str, Any]) -> str | None:
    """The diff a read-only subagent started on: noted at SubagentStart for its id, or else when it was spawned."""
    noted = read_json(start_marker(event)) or read_json(spawn_marker(agent)) or {}
    return noted.get("diff")


def store(agent: str, data: dict[str, Any], event: dict[str, Any] | None = None) -> str | None:
    """File the record, and the test-writer's snapshot; or say why nothing was filed."""
    if problem := task_problem():
        return f"The {agent} record was not filed. {problem}"
    if agent in policy()["agents"]["readonly"]:
        start, diff = started_on(agent, event or {}), change_hash()
        if start is None:
            return f"The {agent} record was not filed: nothing noted the diff it started on. Start it again."
        if start != diff:
            return (
                f"The {agent} record was not filed: the diff changed while it ran ({start} when it started, {diff} "
                "now), so it may not have seen the code as it is. Start it again on the current diff."
            )
    save_record(agent, data)
    tid = active_task()
    if agent == policy()["agents"]["test_writer"] and tid:
        snapshot_tests(tid, [f for f in changed_files() if is_test_file(f) and not main_session_only(tid, f)])
    return None


def on_spawn(event: dict[str, Any]) -> None:
    """PreToolUse(Agent): a recorded subagent starts only when its record can be filed under the active task."""
    agent = (event.get("tool_input") or {}).get("subagent_type") or ""
    if agent in policy()["agents"]["recorded"] and (problem := task_problem()):
        decide("deny", f"Don't start the {agent}: {problem}")
    if agent in policy()["agents"]["readonly"]:
        write_json(spawn_marker(agent), {"diff": change_hash(), "at": now()})


def on_start(event: dict[str, Any]) -> None:
    """SubagentStart: note the diff a reviewer or the verifier starts on. A resumed one keeps the first."""
    if (event.get("agent_type") or "") in policy()["agents"]["readonly"] and not start_marker(event).exists():
        write_json(start_marker(event), {"agent": event.get("agent_type"), "diff": change_hash(), "at": now()})


def on_edit(event: dict[str, Any]) -> None:
    """PostToolUse(Edit|Write|MultiEdit): remember who changed a test file of the active task."""
    tid = active_task()
    path = rel((event.get("tool_input") or {}).get("file_path") or "")
    if not tid or Path(path).is_absolute() or not is_test_file(path) or task_problem():
        return
    found = editors(tid)
    found[path] = sorted({*found.get(path, []), event.get("agent_type") or "main"})
    write_json(state_path("editors", f"{tid}.json"), found)


def handback_marker(event: dict[str, Any]) -> Path:
    return state_path("handbacks", event.get("agent_id") or "unknown")


def on_handback(event: dict[str, Any]) -> None:
    """PreToolUse(SubagentHandback): the report of a background subagent is the tool's `message`."""
    agent = event.get("agent_type") or ""
    if agent not in policy()["agents"]["recorded"]:
        return
    data, errors = check(agent, str((event.get("tool_input") or {}).get("message") or ""))
    if errors:
        decide(
            "deny",
            "Hand back only the JSON record that .claude/schemas/record.schema.json describes. Problems: "
            + "; ".join(errors[:5]),
        )
    unfiled = store(agent, data, event)
    handback_marker(event).write_text(now())
    if unfiled:
        emit({"systemMessage": unfiled})


def on_subagent_stop(event: dict[str, Any]) -> None:
    agent = event.get("agent_type") or ""
    if agent not in policy()["agents"]["recorded"]:
        return
    text = event.get("last_assistant_message") or ""
    marker = handback_marker(event)
    if extract_json(text) is None and marker.exists():
        marker.unlink()
        start_marker(event).unlink(missing_ok=True)
        return  # the record came through SubagentHandback and was stored there
    data, errors = check(agent, text)
    if errors:
        if event.get("stop_hook_active"):
            reasons = "; ".join(errors[:3])
            emit({"systemMessage": f"{agent} returned an invalid record again; nothing was stored: {reasons}"})
        block(
            "Return only the JSON record that .claude/schemas/record.schema.json describes. Problems: "
            + "; ".join(errors[:5])
        )
    unfiled = store(agent, data, event)
    start_marker(event).unlink(missing_ok=True)
    if unfiled:
        emit({"systemMessage": unfiled})


def seen_by_red(snap: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    """What the red run saw, so the commit gate can tell an extra assertion from a new test later: the tests it ran,
    the hashes of the tests it left out, and the helpers and fixtures of each file it left tests out of. A file it ran
    whole has no test left out. A red result from before targets were kept ran every test it holds."""
    targets = set(result.get("targets") or snap["files"])
    tests: dict[str, dict[str, Any]] = {}
    unrun: dict[str, dict[str, str]] = {}
    for path, info in snap["files"].items():
        functions = info["functions"]
        ran = set(functions) if path in targets else {n for n in functions if f"{path}::{n}" in targets}
        tests[path] = {n: f for n, f in functions.items() if n in ran or n.startswith("<")}
        unrun[path] = {n: f.get("hash", "") for n, f in functions.items() if n not in ran and not n.startswith("<")}
    scaffolds = {path: info["scaffold"] for path, info in snap["files"].items() if unrun[path] and "scaffold" in info}
    return {"tests": tests, "unrun": unrun, "scaffolds": scaffolds}


def unfiled(why: str) -> NoReturn:
    """Say that a `just verify` run was not filed, to Claude next to the command's output and to the person.

    P0-14's red run passed but was never filed: the verifier ran `just verify red 2>&1`, which isn't the bare
    recipe, and nothing said so until the commit gate refused the commit.
    """
    message = f"This `just verify` run was not filed: {why}"
    emit(
        {"systemMessage": message, "hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": message}}
    )


def on_verify(event: dict[str, Any]) -> None:
    command = ((event.get("tool_input") or {}).get("command") or "").strip()
    if not VERIFY_COMMAND.fullmatch(command):
        # Only the bare recipe counts: anything chained to it could print a fake result.
        if re.search(r"\bjust\s+verify\b", command):
            unfiled(f"only the bare `just verify`, `just verify red` or `just verify green` is, not `{command[:80]}`.")
        return
    stdout = (event.get("tool_response") or {}).get("stdout") or ""
    line = next(
        (ln for ln in reversed(stdout.splitlines()) if ln.startswith("VERIFY-RESULT ")),
        None,
    )
    if not line:
        unfiled("its output has no VERIFY-RESULT line.")
    result = json.loads(line.removeprefix("VERIFY-RESULT "))
    if result.get("status") != "pass":
        return  # the run says why it failed
    diff = change_hash()
    if result.get("diff") != diff:
        unfiled(f"the diff changed while it ran ({result.get('diff')} at the start, {diff} now). Run it again.")
    if result.get("mode") == "red":
        tid = result.get("task")
        snap = snapshot(tid) if tid else None
        if not snap or result.get("snapshot") != snap.get("id"):
            unfiled("the test-writer's tests changed while it ran. Run it again.")
        write_json(state_path("red", f"{tid}.json"), {**result, **seen_by_red(snap, result), "at": now()})
    else:
        save_record("verify-run", result, diff)


if __name__ == "__main__":
    incoming = read_event()
    match incoming.get("hook_event_name"):
        case "PostToolUse" if incoming.get("tool_name") in EDIT_TOOLS:
            on_edit(incoming)
        case "PostToolUse":
            on_verify(incoming)
        case "PreToolUse" if incoming.get("tool_name") == SPAWN_TOOL:
            on_spawn(incoming)
        case "SubagentStart":
            on_start(incoming)
        case "PreToolUse":
            on_handback(incoming)
        case _:
            on_subagent_stop(incoming)
