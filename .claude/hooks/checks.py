#!/usr/bin/env python3
"""The checks behind the just recipes.

  fast              ruff and pyright on changed Python files (just check-fast)
  full              the same on every tracked Python file (part of just check)
  verify [green]    fast, then the task's tests three times in random order (just verify)
  verify red        the test-writer's new tests must all fail before the code exists
  config            lint the builder kit: settings, agents, skills, rules, policy and task files
  reviewers         the reviewers the current diff needs, one per line
  next [phase]      tasks whose dependencies are done

verify prints a final `VERIFY-RESULT {json}` line; record.py stores it after a successful run.
"""

from __future__ import annotations

import json
import os
import random
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from _lib import (
    KIT,
    ROOT,
    TASK_ID,
    active_task,
    all_tasks,
    change_hash,
    changed_files,
    git,
    is_test_path,
    next_ready,
    parse_front_matter,
    plan_status,
    policy,
    required_reviewers,
    snapshot,
)

STATUSES = {"todo", "planned", "approved", "blocked", "done"}
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}


def run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, check=False, text=True)


def tool(name: str) -> str | None:
    if name in os.environ.get("QA_BUILDER_SKIP_TOOLS", "").split(","):
        return None
    local = ROOT / ".venv" / "bin" / name
    return str(local) if local.exists() else shutil.which(name)


def static(files: list[str]) -> list[str]:
    """ruff format, ruff check and pyright on the given Python files, when those tools exist."""
    files = [f for f in files if f.endswith(".py") and (ROOT / f).is_file()]
    if not files:
        return []
    problems = []
    if ruff := tool("ruff"):
        for args in (
            ["format", "--check", "--quiet"],
            ["check", "--quiet", "--output-format", "concise"],
        ):
            res = run([ruff, *args, *files])
            if res.returncode:
                problems.append(f"ruff {args[0]}: " + (res.stdout + res.stderr).strip()[:2000])
    if pyright := tool("pyright"):
        res = run([pyright, *files])
        if res.returncode:
            problems.append("pyright: " + res.stdout.strip()[-2000:])
    return problems


def pytest_cmd() -> list[str]:
    custom = os.environ.get("QA_BUILDER_PYTEST")
    return shlex.split(custom) if custom else ["uv", "run", "pytest"]


def has_module(name: str) -> bool:
    custom = os.environ.get("QA_BUILDER_PYTEST")
    python = [shlex.split(custom)[0]] if custom else ["uv", "run", "python"]
    return run([*python, "-c", f"import {name}"]).returncode == 0


def emit_result(result: dict[str, Any]) -> int:
    print("VERIFY-RESULT " + json.dumps(result, separators=(",", ":")))
    return 0 if result["status"] == "pass" else 1


def outcomes(junit: Path) -> dict[str, tuple[str, str]]:
    try:
        tree = ET.parse(junit)
    except (OSError, ET.ParseError):
        return {}
    found = {}
    for case in tree.iter("testcase"):
        child = next((c for c in case if c.tag in ("failure", "error", "skipped")), None)
        state = "passed" if child is None else {"failure": "failed", "error": "error", "skipped": "skipped"}[child.tag]
        message = "" if child is None else (child.get("message") or "") + (child.text or "")[:400]
        found[f"{case.get('classname', '')}::{case.get('name', '')}"] = (state, message)
    return found


def task_tests(tid: str | None) -> list[str]:
    snap = snapshot(tid) if tid else None
    tests = set(snap["files"]) if snap else set()
    tests |= {f for f in changed_files() if is_test_path(f) and Path(f).name.startswith("test_") and f.endswith(".py")}
    return sorted(t for t in tests if (ROOT / t).is_file())


def verify(mode: str) -> int:
    tid = active_task()
    result: dict[str, Any] = {
        "mode": mode,
        "task": tid,
        "diff": change_hash(),
        "runs": [],
    }
    if mode == "red":
        snap = snapshot(tid) if tid else None
        if not snap or not snap.get("files"):
            print("No test-writer snapshot for the active task: run the test-writer first.")
            return emit_result({**result, "status": "fail"})
        with tempfile.TemporaryDirectory() as tmp:
            junit = Path(tmp) / "red.xml"
            cmd = [
                *pytest_cmd(),
                *sorted(snap["files"]),
                "-q",
                "-p",
                "no:cacheprovider",
                f"--junitxml={junit}",
            ]
            res = run(cmd)
            found = outcomes(junit)
        print(res.stdout[-3000:])
        passed = [n for n, (s, _) in found.items() if s == "passed"]
        broken = [
            n
            for n, (s, m) in found.items()
            if s == "error" and re.search(r"SyntaxError|IndentationError|fixture '[^']+' not found", m)
        ]
        if passed:
            print("These tests already pass, so they prove nothing yet: " + ", ".join(passed))
        if broken:
            print("These tests are broken rather than red: " + ", ".join(broken))
        ok = bool(found) and not passed and not broken
        return emit_result(
            {
                **result,
                "status": "pass" if ok else "fail",
                "snapshot": snap["id"],
                "failed": sorted(set(found) - set(passed)),
                "runs": [{"cmd": " ".join(cmd), "exit": res.returncode}],
            }
        )
    problems = static(changed_files())
    if problems:
        print("\n".join(problems))
        return emit_result({**result, "status": "fail", "static": "fail"})
    tests = task_tests(tid)
    xdist, randomly = (has_module("xdist"), has_module("pytest_randomly")) if tests else (False, False)
    for _ in range(3 if tests else 0):
        seed = random.randrange(1, 1_000_000)
        cmd = [
            *pytest_cmd(),
            *tests,
            "-q",
            "-p",
            "no:cacheprovider",
            *(["-n", "auto"] if xdist else []),
            *([f"--randomly-seed={seed}"] if randomly else []),
        ]
        res = run(cmd)
        result["runs"].append({"cmd": " ".join(cmd), "exit": res.returncode, "seed": seed})
        out = res.stdout.strip()
        print(out.splitlines()[-1] if out else res.stderr.strip()[-500:])
        if res.returncode:
            print(res.stdout[-3000:])
            break
    if not tests:
        print("No tests belong to this change; static checks only.")
    ok = all(r["exit"] == 0 for r in result["runs"])
    return emit_result({**result, "tests": tests, "status": "pass" if ok else "fail", "static": "pass"})


def regexes(node: Any, key: str = "") -> list[str]:
    if isinstance(node, dict):
        return [rx for k, v in node.items() for rx in regexes(v, k)]
    if isinstance(node, list):
        return [rx for item in node for rx in regexes(item, key)]
    regex_keys = {
        "regex",
        "unless",
        "message",
        "readonly_forbid",
        "write_commands",
        "readonly_allow",
        "verifier_allow",
    }
    return [node] if isinstance(node, str) and key in regex_keys else []


def lint_tasks() -> list[str]:
    problems = []
    tasks = all_tasks()
    ids = [t["id"] for t in tasks]
    known = set(ids)
    if len(known) != len(ids):
        problems.append("Two task files share an id.")
    for task in tasks:
        tid = task["id"]
        if not re.fullmatch(TASK_ID, tid):
            problems.append(f"{tid}: ids look like P1-03")
        if task.get("status") not in STATUSES:
            problems.append(f"{tid}: unknown status {task.get('status')!r}")
        required = ("title", "phase", "sections") + (() if task.get("owner") == "person" else ("files",))
        problems += [f"{tid}: no {key}" for key in required if not task.get(key)]
        if missing := [d for d in task.get("depends", []) if d not in known]:
            problems.append(f"{tid}: unknown dependencies {missing}")
        if "## Acceptance checks" not in task["body"]:
            problems.append(f"{tid}: no Acceptance checks section")
        row = plan_status(tid)
        if row and (row == "done") != (task.get("status") == "done"):
            problems.append(f"PLAN.md says {tid} is {row}, but its task file says {task.get('status')}")
    plan = ROOT / "docs" / "progress" / "PLAN.md"
    text = plan.read_text(encoding="utf-8") if plan.exists() else ""
    return problems + [f"PLAN.md doesn't list {tid}" for tid in ids if tid not in text]


def config() -> list[str]:
    problems: list[str] = []
    settings = json.loads((KIT / "settings.json").read_text(encoding="utf-8"))
    for event, groups in settings.get("hooks", {}).items():
        for group in groups:
            for hook in group.get("hooks", []):
                problems.extend(
                    f"settings.json {event}: missing hook script {arg}"
                    for arg in hook.get("args", [])
                    if arg.endswith(".py") and not Path(arg.replace("${CLAUDE_PROJECT_DIR}", str(ROOT))).is_file()
                )
    agents = policy()["agents"]
    for name in agents["recorded"]:
        path = KIT / "agents" / f"{name}.md"
        if not path.is_file():
            problems.append(f"agents/{name}.md is missing")
            continue
        meta, body = parse_front_matter(path.read_text(encoding="utf-8"))
        problems += [
            f"agents/{name}.md: no {key}" for key in ("name", "description", "tools", "model") if not meta.get(key)
        ]
        if meta.get("name") != name:
            problems.append(f"agents/{name}.md: its name is {meta.get('name')!r}")
        if name in agents["readonly"] and EDIT_TOOLS & {t.strip() for t in str(meta.get("tools", "")).split(",")}:
            problems.append(f"agents/{name}.md: a read-only agent has edit tools")
        if "record.schema.json" not in body:
            problems.append(f"agents/{name}.md: doesn't ask for the JSON record")
    for folder in sorted(p for p in (KIT / "skills").iterdir() if p.is_dir()):
        skill = folder / "SKILL.md"
        if not skill.is_file():
            problems.append(f"skills/{folder.name}: no SKILL.md")
            continue
        meta, _ = parse_front_matter(skill.read_text(encoding="utf-8"))
        if not meta.get("description") or len(str(meta["description"])) > 1536:
            problems.append(f"skills/{folder.name}: description missing or over 1,536 characters")
        if meta.get("name", folder.name) != folder.name:
            problems.append(f"skills/{folder.name}: name doesn't match its folder")
    for rule in sorted((KIT / "rules").glob("*.md")):
        if "paths" not in parse_front_matter(rule.read_text(encoding="utf-8"))[0]:
            problems.append(f"rules/{rule.name}: no paths front matter")
    for rx in regexes(policy()):
        try:
            re.compile(rx)
        except re.error as exc:
            problems.append(f"policy.toml: bad regex {rx!r}: {exc}")
    if len((ROOT / "CLAUDE.md").read_text(encoding="utf-8").splitlines()) > 200:
        problems.append("CLAUDE.md is over 200 lines")
    json.loads((KIT / "schemas" / "record.schema.json").read_text(encoding="utf-8"))
    return problems + lint_tasks()


def main(argv: list[str]) -> int:
    command = argv[1] if len(argv) > 1 else ""
    if command == "verify":
        return verify(argv[2] if len(argv) > 2 else "green")
    if command == "reviewers":
        print("\n".join(required_reviewers(changed_files())))
        return 0
    if command == "next":
        print("\n".join(next_ready(argv[2] if len(argv) > 2 else None)))
        return 0
    if command == "phase" and len(argv) > 2:
        tasks = [t for t in all_tasks() if str(t.get("phase")) == argv[2]]
        for task in tasks:
            print(f"{task['id']}  {task.get('status', '?'):9} {task.get('title', '')}")
        left = [t["id"] for t in tasks if t.get("status") != "done"]
        print(f"{len(tasks) - len(left)} of {len(tasks)} done" + (f"; not done: {', '.join(left)}" if left else ""))
        return 0
    checks = {
        "fast": lambda: static(changed_files()),
        "full": lambda: static(git("ls-files", "*.py").split()),
        "config": config,
    }
    if command not in checks:
        print(__doc__)
        return 2
    problems = checks[command]()
    print("\n".join(problems) if problems else f"{command}: ok")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
