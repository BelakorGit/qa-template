#!/usr/bin/env python3
"""The checks behind the just recipes.

  fast              ruff and pyright on changed Python files (just check-fast)
  full              the same on every tracked Python file (part of just check-kit)
  verify [green]    fast, then the task's tests three times, one pytest run per pytest configuration
                    (just verify): in random order and in parallel once pytest-randomly and pytest-xdist
                    are installed, and it says when they aren't
  verify red        the test-writer's new and changed tests must all fail before the code exists, and none
                    may skip unless the plan accepts the skip; a file that is new, or whose helpers or
                    fixtures changed, runs whole
  config            lint the builder kit: settings, agents, skills, rules, policy and task files
  reviewers         the reviewers the current diff needs, one per line
  next [phase]      tasks whose dependencies are done
  records           what the commit gate would find filed: the records for the current diff, and the active
                    task's red run, read-only
  base              fetch origin; refuse a local main behind origin/main, or a branch without it

verify prints a final `VERIFY-RESULT {json}` line; record.py stores it after a successful run.
"""

from __future__ import annotations

import ast
import json
import os
import random
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from _lib import (
    KIT,
    NAME_THE_SKIP,
    ROOT,
    STATE,
    TASK_ID,
    active_task,
    all_tasks,
    branch,
    change_hash,
    changed_files,
    file_at,
    git,
    has_head,
    is_test_path,
    next_ready,
    parse_front_matter,
    plan_status,
    policy,
    project_environment,
    read_json,
    records,
    required_reviewers,
    scaffold_hash,
    skips_the_plan_names,
    snapshot,
    task_problem,
    test_signature,
)

STATUSES = {"todo", "planned", "approved", "blocked", "done"}
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}


def run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, check=False, text=True)


def tool(name: str) -> str | None:
    if name in os.environ.get("QA_BUILDER_SKIP_TOOLS", "").split(","):
        return None
    local = project_environment() / "bin" / name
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
        # pyproject.toml points pyright at the checkout's .venv; only --venvpath wins over that. It changes the parent
        # folder and not the name, so the environment itself must be called .venv, as the devcontainer's is.
        elsewhere = os.environ.get("UV_PROJECT_ENVIRONMENT")
        where = ["--venvpath", str(project_environment().parent)] if elsewhere else []
        res = run([pyright, *where, *files])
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


def has_pytest_config(folder: Path) -> bool:
    """Whether pytest would take its configuration from a file in this folder."""
    if (folder / "pytest.ini").is_file() or (folder / ".pytest.ini").is_file():
        return True
    pyproject = folder / "pyproject.toml"
    try:
        if pyproject.is_file() and "pytest" in tomllib.loads(pyproject.read_text(encoding="utf-8")).get("tool", {}):
            return True
    except tomllib.TOMLDecodeError:
        pass
    for name, section in (("tox.ini", "pytest"), ("setup.cfg", "tool:pytest")):
        cfg = folder / name
        if cfg.is_file() and re.search(rf"^\[{re.escape(section)}\]", cfg.read_text(encoding="utf-8"), re.MULTILINE):
            return True
    return False


def config_groups(tests: list[str]) -> list[tuple[str, list[str]]]:
    """The tests grouped by the pytest configuration nearest each, as (folder, tests).

    One pytest run reads a single configuration, the one nearest the folder its paths share. Tests
    under framework_tests/, which has its own pytest.ini (ADR 0024), and tests under tests/ would
    otherwise run together with the root's configuration and the qakit plugin on.
    """
    groups: dict[str, list[str]] = {}
    for test in tests:
        folder = (ROOT / test).parent
        while folder != ROOT and folder.is_relative_to(ROOT) and not has_pytest_config(folder):
            folder = folder.parent
        key = folder.relative_to(ROOT).as_posix() if folder.is_relative_to(ROOT) and folder != ROOT else ""
        groups.setdefault(key, []).append(test)
    return sorted(groups.items())


def rootdir(folder: str) -> str:
    """pytest names each test from its rootdir. Without a configuration file it takes the folder its paths share,
    so the names would depend on which tests run; this pins it to the configuration's folder, which the names of
    both runs are prefixed with."""
    return f"--rootdir={ROOT / folder if folder else ROOT}"


def red_targets(files: list[str]) -> list[str]:
    """What the red run must see fail: of a file that already existed, only its new and changed tests.

    P0-12 found that a new test could never join a file whose tests already passed: the red run took the whole
    file and refused every test that passed. A file the test-writer made runs whole, and so does one whose code
    beside its tests changed, such as a helper or a fixture, since its old tests may then check something new.
    """
    targets = []
    for path in files:
        full = ROOT / path
        now = full.read_text(encoding="utf-8") if full.is_file() else ""
        before = file_at("HEAD", path) if has_head() else None
        if before is None or scaffold_hash(before) != scaffold_hash(now):
            targets.append(path)
            continue
        old, new = test_signature(before), test_signature(now)
        targets += [
            f"{path}::{name}"
            for name, signature in new.items()
            if not name.startswith("<") and old.get(name, {}).get("hash") != signature["hash"]
        ]
    return targets


def node_of(name: str) -> tuple[str, str] | None:
    """The test file and test a JUnit name stands for, such as ("tests/test_calc.py", "TestA::test_b") for
    `tests.test_calc.TestA::test_b[1]`: the longest dotted part that names a file, then its classes and the test."""
    module, _, test = name.partition("::")
    parts = module.split(".")
    for k in range(len(parts), 0, -1):
        path = "/".join(parts[:k]) + ".py"
        if (ROOT / path).is_file():
            return path, "::".join([*parts[k:], re.sub(r"\[.*\]$", "", test)])
    return None


def skip_accepted(tid: str | None, name: str) -> bool:
    """Whether the approved plan accepts the skip of this test, as the commit gate reads it (_lib.skips_the_plan_names):
    with the ticket its reason names, as the test-writer's snapshot of the file saw it."""
    snap = snapshot(tid) if tid else None
    node = node_of(name)
    if not snap or not node or node[0] not in snap["files"]:
        return False
    info = snap["files"][node[0]]["functions"].get(node[1])
    return info is not None and skips_the_plan_names(tid)(*node, info)


def unproven(tid: str | None, seen: dict[str, set[str]]) -> list[str]:
    """Tests whose red run doesn't prove them, read from the outcomes rather than the code, so a skip from a
    marker, a helper, a fixture or a conftest.py hook counts alike: one skipped in the red run that passes now,
    one that failed there and is skipped now, and, since the phase 0 gate, one skipped in both, which neither run
    saw fail, unless the plan accepts that skip. A red run from before the kit kept its skips has none."""
    red = (read_json(STATE / "red" / f"{tid}.json") or {}) if tid else {}
    if "skipped" not in red:
        return []
    skipped = set(red["skipped"])
    failed = set(red.get("failed", [])) - skipped
    problems = []
    for name in sorted(seen):
        if name in skipped and "passed" in seen[name]:
            problems.append(f"{name} was skipped in the red run and passes now, so it was never seen failing")
        elif name in failed and "skipped" in seen[name]:
            problems.append(f"{name} failed in the red run and is skipped now, so it no longer checks the change")
        elif name in skipped and seen[name] == {"skipped"} and not skip_accepted(tid, name):
            problems.append(f"{name} was skipped in the red run and is skipped now, so no run saw it fail")
    return problems


def unparsed(paths: list[str]) -> list[str]:
    """The files Python can't parse: their tests error out at collection, which is no proof that they are red."""
    found = []
    for path in paths:
        try:
            ast.parse((ROOT / path).read_text(encoding="utf-8"))
        except (OSError, SyntaxError, ValueError) as exc:
            found.append(f"{path} ({exc.__class__.__name__}: {exc})")
    return found


def verify(mode: str) -> int:
    tid = active_task()
    result: dict[str, Any] = {
        "mode": mode,
        "task": tid,
        "diff": change_hash(),
        "runs": [],
    }
    if problem := task_problem():
        print(problem)
        return emit_result({**result, "status": "fail"})
    if mode == "red":
        snap = snapshot(tid) if tid else None
        if not snap or not snap.get("files"):
            print("No test-writer snapshot for the active task: run the test-writer first.")
            return emit_result({**result, "status": "fail"})
        targets = red_targets(sorted(snap["files"]))
        if not targets:
            print("The test-writer's files hold no new or changed test, so the red run has nothing to see fail.")
            return emit_result({**result, "status": "fail"})
        if broken_files := unparsed(sorted({t.partition("::")[0] for t in targets})):
            print("These test files don't parse, so their tests can't be shown failing: " + "; ".join(broken_files))
            return emit_result({**result, "status": "fail", "targets": targets})
        found: dict[str, tuple[str, str]] = {}
        silent: list[str] = []
        with tempfile.TemporaryDirectory() as tmp:
            for k, (folder, group) in enumerate(config_groups(targets)):
                junit = Path(tmp) / f"red-{k}.xml"
                cmd = [*pytest_cmd(), *group, "-q", "-p", "no:cacheprovider", f"--junitxml={junit}", rootdir(folder)]
                res = run(cmd)
                print(res.stdout[-3000:] or res.stderr[-1000:])
                result["runs"].append({"cmd": " ".join(cmd), "exit": res.returncode})
                got = outcomes(junit)
                silent += [] if got else group  # pytest stopped before any test, such as on a bad setting
                prefix = f"{folder}/" if folder else ""  # each run names its tests from its own root folder
                found |= {prefix + name: outcome for name, outcome in got.items()}
        if silent:
            print("No test results came back for these files, so they never ran: " + ", ".join(silent))
        passed = [n for n, (s, _) in found.items() if s == "passed"]
        skipped = sorted(n for n, (s, _) in found.items() if s == "skipped")
        broken = [
            n
            for n, (s, m) in found.items()
            if s == "error" and re.search(r"SyntaxError|IndentationError|fixture '[^']+' not found", m)
        ]
        if passed:
            print("These tests already pass, so they prove nothing yet: " + ", ".join(passed))
        if broken:
            print("These tests are broken rather than red: " + ", ".join(broken))
        refused = [n for n in skipped if not skip_accepted(tid, n)]
        if refused:
            print(
                "These tests were skipped, so this run didn't see them fail: " + ", ".join(refused) + ". A new or "
                "changed test must fail before the code exists. " + NAME_THE_SKIP
            )
        ok = bool(found) and not passed and not broken and not silent and not refused
        return emit_result(
            {
                **result,
                "status": "pass" if ok else "fail",
                "snapshot": snap["id"],
                "targets": targets,
                "failed": sorted(set(found) - set(passed)),
                "skipped": skipped,
            }
        )
    problems = static(changed_files())
    if problems:
        print("\n".join(problems))
        return emit_result({**result, "status": "fail", "static": "fail"})
    tests = task_tests(tid)
    groups = config_groups(tests)
    xdist, randomly = (has_module("xdist"), has_module("pytest_randomly")) if tests else (False, False)
    if tests and not (xdist and randomly):
        missing = [name for name, there in (("pytest-randomly", randomly), ("pytest-xdist", xdist)) if not there]
        print(
            f"{' and '.join(missing)} {'is' if len(missing) == 1 else 'are'} not installed, so the three rounds run "
            + ("in the same order" if not randomly else "in random order")
            + (" on one process." if not xdist else ", in parallel.")
        )
    result["order"] = "random" if randomly else "fixed"
    failed = False
    seen: dict[str, set[str]] = {}  # each test's outcomes over the rounds
    with tempfile.TemporaryDirectory() as tmp:
        for round_ in range(3 if tests else 0):
            seed = random.randrange(1, 1_000_000)
            for k, (folder, group) in enumerate(groups):
                junit = Path(tmp) / f"green-{round_}-{k}.xml"
                cmd = [
                    *pytest_cmd(),
                    *group,
                    "-q",
                    "-p",
                    "no:cacheprovider",
                    *(["-n", "auto"] if xdist else []),
                    *([f"--randomly-seed={seed}"] if randomly else []),
                    f"--junitxml={junit}",
                    rootdir(folder),
                ]
                res = run(cmd)
                result["runs"].append({"cmd": " ".join(cmd), "exit": res.returncode, "seed": seed})
                out = res.stdout.strip()
                print(out.splitlines()[-1] if out else res.stderr.strip()[-500:])
                prefix = f"{folder}/" if folder else ""  # named as the red run names them
                for name, (state, _) in outcomes(junit).items():
                    seen.setdefault(prefix + name, set()).add(state)
                if res.returncode:
                    print(res.stdout[-3000:])
                    failed = True
                    break
            if failed:
                break
    if not tests:
        print("No tests belong to this change; static checks only.")
    ok = all(r["exit"] == 0 for r in result["runs"])
    if ok and (problems := unproven(tid, seen)):
        print("The red run didn't prove these tests: " + "; ".join(problems) + ".")
        print(
            "A test must fail without the code, not skip. It goes back to the test-writer, and the rewritten "
            "test needs a red run of its own: ask the person how."
        )
        ok = False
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
        "branch",
        "readonly_forbid",
        "write_commands",
        "readonly_allow",
        "verifier_allow",
        "inline_code",
        "interpreters",
        "secret_files",
        "secret_files_allow",
        "secret_text",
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


def base() -> list[str]:
    """Where new work would start: local main behind origin/main, or a branch without origin/main.

    A task read from an old main misses what was merged since (P0-06 began from one). Claude can't
    update main itself when the update touches guardrail files the sandbox keeps read-only, so the
    commands go to the person.
    """
    if "origin" not in git("remote").split():
        print("No origin remote, so there is nothing to compare with.")
        return []
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    try:
        res = subprocess.run(
            ["git", "fetch", "--quiet", "origin", "main"],
            cwd=ROOT,
            capture_output=True,
            check=False,
            text=True,
            env=env,
            timeout=60,
        )
        note = res.stderr.strip() if res.returncode else ""
    except subprocess.TimeoutExpired:
        note = "no answer within 60 s"
    if note:
        print(f"Couldn't fetch origin ({note[:200]}), so this compares with the last fetch.")
    upstream = git("rev-parse", "--verify", "--quiet", "origin/main").strip()
    if not upstream:
        return []  # nothing pushed yet
    problems = []
    behind = git("rev-list", "--count", "main..origin/main").strip()
    if git("rev-parse", "--verify", "--quiet", "main").strip() and behind not in ("", "0"):
        problems.append(f"Local main is {behind} commit(s) behind origin/main, so its task files may be out of date.")
    current = branch()
    if run(["git", "merge-base", "--is-ancestor", "origin/main", "HEAD"]).returncode:
        problems.append(f"The current branch, {current}, doesn't contain origin/main.")
    if problems:
        steps = "git switch main && git pull --ff-only"
        if current not in ("main", "HEAD", ""):
            steps += f" && git switch {current} && git merge --ff-only main"
        problems.append(
            "Stop and ask the person to run this in a normal terminal, outside Claude Code, because the "
            f"update may change guardrail files the sandbox keeps read-only: {steps}"
        )
        if git("status", "--porcelain", "--untracked-files=no").strip():
            problems.append("This branch has uncommitted changes: decide with the person whether to update first.")
    return problems


def filed() -> list[str]:
    """What the commit gate would find filed, one line each, without changing anything.

    The state folder lies in .claude/, which no shell command may read through an interpreter, so in P0-14 Claude
    couldn't look whether its red run had been filed; it had not, and only the commit gate said so.
    """
    diff, tid = change_hash(), active_task()
    lines = [f"diff {diff}, active task {tid or 'none'}"]
    found = records(diff)
    for name, record in found.items():
        verdict = record.get("status") or record.get("verdict") or "?"
        lines.append(f"  {name}: {verdict}, filed under {record.get('task')} at {record.get('at', '?')}")
    if not found:
        lines.append("  no record is filed for this diff")
    if tid:
        red, snap = read_json(STATE / "red" / f"{tid}.json") or {}, snapshot(tid)
        if not red:
            lines.append(f"red run of {tid}: none filed")
        else:
            current = (
                "the test-writer's current tests"
                if snap and red.get("snapshot") == snap.get("id")
                else ("older tests than the test-writer's current ones")
            )
            lines.append(
                f"red run of {tid}: filed at {red.get('at', '?')}, {len(red.get('failed', []))} failed, for {current}"
            )
    return lines


def main(argv: list[str]) -> int:
    command = argv[1] if len(argv) > 1 else ""
    if command == "records":
        print("\n".join(filed()))
        return 0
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
        "base": base,
    }
    if command not in checks:
        print(__doc__)
        return 2
    problems = checks[command]()
    print("\n".join(problems) if problems else f"{command}: ok")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
