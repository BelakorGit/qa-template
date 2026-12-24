"""Shared helpers for the builder-kit hooks (blueprint section 23, Phase 0.0).

Standard library only, so every hook runs with plain python3 before any `uv sync`.
"""

from __future__ import annotations

import ast
import datetime as dt
import fnmatch
import hashlib
import json
import os
import re
import shlex
import stat
import subprocess
import sys
import tempfile
import tomllib
from collections import Counter
from collections.abc import Callable, Iterable
from functools import cache
from pathlib import Path
from typing import Any, NoReturn

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2]).resolve()
KIT = ROOT / ".claude"
STATE = KIT / "state"
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
TASK_ID = r"P\d+(?:\.\d+)?-\d{2}"
BOOKKEEPING = ":(exclude)docs/progress"
SERIOUS = ("blocker", "major")

# --- hook input and output ---------------------------------------------------------------


def read_event() -> dict[str, Any]:
    raw = sys.stdin.read()
    return json.loads(raw) if raw.strip() else {}


def emit(payload: dict[str, Any]) -> NoReturn:
    print(json.dumps(payload))
    sys.exit(0)


def decide(decision: str, reason: str) -> NoReturn:
    """PreToolUse: allow, deny or ask, with the reason shown to Claude or the person."""
    emit(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": decision,
                "permissionDecisionReason": reason,
            }
        }
    )


def block(reason: str) -> NoReturn:
    """UserPromptSubmit, PostToolUse, Stop and SubagentStop: block with a reason."""
    emit({"decision": "block", "reason": reason})


def add_context(event: str, text: str) -> NoReturn:
    emit({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}})


def now() -> str:
    return dt.datetime.now(dt.UTC).isoformat(timespec="seconds")


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


# --- policy and paths --------------------------------------------------------------------


@cache
def policy() -> dict[str, Any]:
    with (KIT / "hooks" / "policy.toml").open("rb") as fh:
        return tomllib.load(fh)


def rel(path: str | os.PathLike[str]) -> str:
    p = Path(path)
    if p.is_absolute():
        try:
            p = p.resolve().relative_to(ROOT)
        except ValueError:
            return p.as_posix()
    return p.as_posix().removeprefix("./")


def matches(path: str, patterns: Iterable[str]) -> bool:
    return any(
        fnmatch.fnmatchcase(path, pat) or (pat.startswith("**/") and fnmatch.fnmatchcase(path, pat[3:]))
        for pat in patterns
    )


def is_test_path(path: str) -> bool:
    return matches(path, policy()["paths"]["tests"])


def is_test_file(path: str) -> bool:
    """A test module or conftest under the test paths: what the test-writer's snapshot claims.

    Helpers next to the tests (a rules module, test data) stay with whoever wrote them.
    """
    name = Path(path).name
    named = name.startswith("test_") or name.endswith("_test.py") or name == "conftest.py"
    return name.endswith(".py") and named and is_test_path(path)


def is_progress(path: str) -> bool:
    return matches(path, policy()["paths"]["progress"])


# --- shell commands ----------------------------------------------------------------------

HEREDOC = re.compile(r"<<(-?)[ \t]*(['\"]?)([A-Za-z_][\w.-]*)\2")

Segment = tuple[str, str, str]


# One pass of a character scanner; splitting it up would scatter the quote and heredoc state.
def split_shell(command: str) -> tuple[list[Segment], list[tuple[int, int]]]:  # noqa: PLR0912, PLR0915
    """Split at `&&`, `||`, `;`, `|`, `|&`, `&` and newlines outside quotes and heredoc bodies.

    Returns each command as (head, body, separator): the head is its text with any quoted strings,
    even ones that span lines; the body is the text of its heredocs; the separator is what ended it.
    Also returns the spans of quoted text.
    """
    found: list[Segment] = []
    spans: list[tuple[int, int]] = []
    head: list[str] = []
    body: list[str] = []
    pending: list[tuple[str, bool]] = []
    quote, start, i, n = "", 0, 0, len(command)

    def flush(separator: str = "") -> None:
        text = "".join(head).strip()
        if text or body:
            found.append((text, "".join(body), separator))
        head.clear()
        body.clear()

    while i < n:
        c = command[i]
        if quote:
            head.append(c)
            if c == "\\" and quote == '"' and i + 1 < n:
                head.append(command[i + 1])
                i += 2
                continue
            if c == quote:
                spans.append((start, i))
                quote = ""
            i += 1
            continue
        if c in "'\"":
            quote, start = c, i
            head.append(c)
            i += 1
            continue
        if c == "\\" and i + 1 < n:
            head.append(command[i : i + 2])
            i += 2
            continue
        if command.startswith("<<<", i):
            head.append("<<<")
            i += 3
            continue
        if match := HEREDOC.match(command, i):
            pending.append((match.group(3), match.group(1) == "-"))
            head.append(match.group(0))
            i = match.end()
            continue
        if c == "\n":
            i += 1
            for delimiter, strip_tabs in pending:
                while i < n:
                    j = command.find("\n", i)
                    end = n if j == -1 else j
                    line = command[i:end]
                    i = n if j == -1 else j + 1
                    if (line.lstrip("\t") if strip_tabs else line) == delimiter:
                        break
                    body.append(line + "\n")
            pending.clear()
            flush("\n")
            continue
        if command[i : i + 2] in ("&&", "||", "|&"):
            flush(command[i : i + 2])
            i += 2
            continue
        if c in ";|" or (c == "&" and command[i - 1 : i] not in (">", "<") and command[i + 1 : i + 2] != ">"):
            flush(c)
            i += 1
            continue
        head.append(c)
        i += 1
    if quote:
        spans.append((start, n))
    flush()
    return found, spans


def words(text: str) -> list[str]:
    try:
        return shlex.split(text, posix=True)
    except ValueError:
        return text.split()


# --- git -----------------------------------------------------------------------------------


def git(*args: str, env: dict[str, str] | None = None) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=False, text=True, env=env).stdout


def has_head() -> bool:
    return (
        subprocess.run(
            ["git", "rev-parse", "--verify", "-q", "HEAD"],
            cwd=ROOT,
            capture_output=True,
            check=False,
        ).returncode
        == 0
    )


def branch() -> str:
    return git("rev-parse", "--abbrev-ref", "HEAD").strip()


# While one of Claude's sandboxed commands runs, the sandbox puts empty stand-ins over these names
# at the repo root. They are not changes; counting them would make a sandboxed `just verify` tie its
# result to a different diff than the hooks compute outside the sandbox, so the result is never kept.
SANDBOX_STANDINS = (
    ".bash_profile",
    ".bashrc",
    ".gitconfig",
    ".gitmodules",
    ".idea",
    ".mcp.json",
    ".profile",
    ".ripgreprc",
    ".vscode",
    ".zprofile",
    ".zshrc",
)


def is_standin(path: Path) -> bool:
    """An empty regular file, or a character device such as the /dev/null the sandbox mounts."""
    try:
        st = path.lstat()
    except OSError:
        return False
    return stat.S_ISCHR(st.st_mode) or (stat.S_ISREG(st.st_mode) and st.st_size == 0)


def sandbox_standins() -> list[str]:
    """Untracked paths at the repo root that carry a sandbox stand-in name and look like one."""
    untracked = git("ls-files", "--others", "--exclude-standard", "--", *SANDBOX_STANDINS).splitlines()
    return [p for p in untracked if p in SANDBOX_STANDINS and is_standin(ROOT / p)]


def _on_worktree_index(fn: Callable[[dict[str, str], str], str]) -> str:
    """Run fn(env, base) on a throwaway index holding HEAD plus every change, staged or not."""
    with tempfile.TemporaryDirectory() as tmp:
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(tmp) / "index")}
        base = "HEAD" if has_head() else EMPTY_TREE
        if base == "HEAD":
            git("read-tree", "HEAD", env=env)
        skip = [f":(exclude,literal){p}" for p in sandbox_standins()]
        res = subprocess.run(
            ["git", "add", "-A", "--", ".", *skip], cwd=ROOT, capture_output=True, check=False, text=True, env=env
        )
        if res.returncode != 0:
            # Without this, a failed add leaves the index at HEAD and every check sees "no changes".
            raise RuntimeError(f"git add on the throwaway index failed: {res.stderr.strip()}")
        return fn(env, base)


def change_hash() -> str:
    """The hash every record is tied to: all changes against HEAD, bookkeeping excluded."""
    return sha(
        _on_worktree_index(lambda env, base: git("diff", "--cached", "--binary", base, "--", ".", BOOKKEEPING, env=env))
    )


def changed_files(include_progress: bool = False) -> list[str]:
    spec = ["--", "."] if include_progress else ["--", ".", BOOKKEEPING]
    out = _on_worktree_index(
        lambda env, base: git("diff", "--cached", "--name-only", "--no-renames", base, *spec, env=env)
    )
    return [line for line in out.splitlines() if line]


def added_text() -> str:
    """Every line the current changes add, for secret scanning."""
    diff = _on_worktree_index(lambda env, base: git("diff", "--cached", "-U0", base, "--", ".", BOOKKEEPING, env=env))
    return "\n".join(line[1:] for line in diff.splitlines() if line.startswith("+") and not line.startswith("+++"))


def file_at(rev: str, path: str) -> str | None:
    res = subprocess.run(["git", "show", f"{rev}:{path}"], cwd=ROOT, capture_output=True, check=False, text=True)
    return res.stdout if res.returncode == 0 else None


# --- state: records, tasks, approvals, snapshots ---------------------------------------------


def state_path(*parts: str) -> Path:
    path = STATE.joinpath(*parts)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def read_json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def active_task() -> str | None:
    path = STATE / "active_task"
    return (path.read_text().strip() or None) if path.exists() else None


def set_active_task(tid: str) -> None:
    state_path("active_task").write_text(tid)


def save_record(kind: str, data: dict[str, Any], diff: str | None = None) -> dict[str, Any]:
    diff = diff or change_hash()
    record = {**data, "kind": kind, "diff": diff, "task": active_task(), "at": now()}
    write_json(state_path("records", diff, f"{kind}.json"), record)
    return record


def records(diff: str) -> dict[str, dict[str, Any]]:
    folder = STATE / "records" / diff
    return {p.stem: read_json(p, {}) for p in sorted(folder.glob("*.json"))} if folder.is_dir() else {}


def parse_front_matter(text: str) -> tuple[dict[str, Any], str]:
    """Simple front matter: `key: value` lines, with lists written as JSON arrays."""
    if not text.startswith("---\n"):
        return {}, text
    end = text.find("\n---", 4)
    if end == -1:
        return {}, text
    meta: dict[str, Any] = {}
    for line in text[4:end].splitlines():
        key, sep, value = line.partition(":")
        if not sep or line.startswith((" ", "#", "-")):
            continue
        value = value.strip()
        if value.startswith("["):
            try:
                meta[key.strip()] = json.loads(value[: value.rfind("]") + 1])
            except json.JSONDecodeError:
                meta[key.strip()] = []
        else:
            meta[key.strip()] = re.sub(r"\s+#.*$", "", value).strip().strip('"')
    return meta, text[end + 4 :].lstrip("\n")


def task_path(tid: str) -> Path:
    return ROOT / policy()["paths"]["tasks_dir"] / f"{tid}.md"


def load_task(tid: str) -> dict[str, Any] | None:
    path = task_path(tid)
    if not path.exists():
        return None
    meta, body = parse_front_matter(path.read_text(encoding="utf-8"))
    return {**meta, "id": meta.get("id") or tid, "body": body}


def phase_key(tid: str) -> tuple[float, int]:
    m = re.match(r"P(\d+(?:\.\d+)?)-(\d+)", tid)
    if not m:
        return (999.0, 0)
    return (-1.0 if m[1] == "0.0" else float(m[1]), int(m[2]))


def all_tasks() -> list[dict[str, Any]]:
    folder = ROOT / policy()["paths"]["tasks_dir"]
    ids = sorted((p.stem for p in folder.glob("P*.md")), key=phase_key)
    return [t for tid in ids if (t := load_task(tid))]


def next_ready(phase: str | None = None) -> list[str]:
    tasks = all_tasks()
    done = {t["id"] for t in tasks if t.get("status") == "done"}
    return [
        t["id"]
        for t in tasks
        if t.get("status") in ("todo", "planned", "approved")
        and (phase is None or str(t.get("phase")) == phase)
        and all(d in done for d in t.get("depends", []))
    ]


def md_section(body: str, name: str) -> str:
    match = re.search(rf"^## {re.escape(name)}[ \t]*\n(.*?)(?=^## |\Z)", body, re.MULTILINE | re.DOTALL)
    return match.group(1).strip() if match else ""


def approval_basis(text: str) -> str | None:
    """What a person approves: the Plan section plus the task's allowed files."""
    meta, body = parse_front_matter(text)
    plan = "\n".join(
        line for line in md_section(body, "Plan").splitlines() if not re.fullmatch(r"\s*_.*_\s*", line)
    ).strip()
    return sha(plan + "\n" + json.dumps(meta.get("files", []))) if plan else None


def current_basis(tid: str) -> str | None:
    path = task_path(tid)
    return approval_basis(path.read_text(encoding="utf-8")) if path.exists() else None


def approval(tid: str) -> dict[str, Any] | None:
    return read_json(STATE / "approvals" / f"{tid}.json")


def is_approved(tid: str) -> bool:
    record, basis = approval(tid), current_basis(tid)
    return bool(record and basis and record.get("basis") == basis)


# --- tests: signatures and the test-writer's snapshot -----------------------------------------

ASSERT_CALLS = {"expect", "raises", "warns", "eventually", "assert_snapshot"}
SKIP_NAMES = {"skip", "skipif", "xfail", "importorskip"}


def _name(node: ast.AST) -> str:
    target = node.func if isinstance(node, ast.Call) else node
    if isinstance(target, ast.Attribute):
        return target.attr
    return target.id if isinstance(target, ast.Name) else ""


def _is_assert(node: ast.AST) -> bool:
    if isinstance(node, ast.Assert):
        return True
    return isinstance(node, ast.Call) and (_name(node) in ASSERT_CALLS or _name(node).startswith(("assert_", "to_")))


def _is_skip(node: ast.AST) -> bool:
    return isinstance(node, (ast.Call, ast.Attribute)) and _name(node) in SKIP_NAMES


def test_signature(source: str) -> dict[str, dict[str, Any]]:
    """Per test function: its assertions, skip or xfail markers and a formatting-blind hash."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return {}
    found: dict[str, dict[str, Any]] = {}

    def visit(body: list[ast.stmt], prefix: str = "") -> None:
        for node in body:
            if isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
                visit(node.body, f"{node.name}::")
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
                inner = list(ast.walk(node))
                found[prefix + node.name] = {
                    "asserts": sum(map(_is_assert, inner)),
                    "assertions": sorted(ast.unparse(n) for n in inner if _is_assert(n)),
                    "skips": sum(map(_is_skip, inner)),
                    "hash": sha(ast.dump(node)),
                }

    visit(tree.body)
    defs = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
    module_skips = sum(_is_skip(n) for stmt in tree.body if not isinstance(stmt, defs) for n in ast.walk(stmt))
    found["<module>"] = {"asserts": 0, "assertions": [], "skips": module_skips, "hash": ""}
    return found


test_signature.__test__ = False  # type: ignore[attr-defined]  # not a pytest test


def weakened(old: dict[str, dict[str, Any]], new: dict[str, dict[str, Any]]) -> list[str]:
    problems = []
    for name, before in old.items():
        after = new.get(name)
        if after is None:
            problems.append(f"{name} was removed")
            continue
        if after["asserts"] < before["asserts"]:
            problems.append(f"{name} lost assertions ({before['asserts']} -> {after['asserts']})")
        if after["skips"] > before["skips"]:
            problems.append(f"{name} gained a skip or xfail")
    return problems


def changed_since_red(red: dict[str, dict[str, Any]], files: dict[str, Any]) -> list[str]:
    """What a red run never saw, comparing its tests with the snapshot's.

    A test that kept every assertion it had in the red run still fails on the code before the
    change, so more assertions are fine. A test added, removed, rewritten or newly skipped since
    needs a red run of its own.
    """
    problems = []
    for path in sorted(set(red) | set(files)):
        before = red.get(path, {})
        after = (files.get(path) or {}).get("functions", {})
        problems.extend(f"{path}::{name} was added after the red run" for name in sorted(set(after) - set(before)))
        problems.extend(f"{path}::{name} was removed after the red run" for name in sorted(set(before) - set(after)))
        for name in sorted(set(before) & set(after)):
            old, new = before[name], after[name]
            if "assertions" not in old or Counter(old["assertions"]) - Counter(new.get("assertions", [])):
                problems.append(f"{path}::{name} lost or changed an assertion it had in the red run")
            if new.get("skips", 0) > old.get("skips", 0):
                problems.append(f"{path}::{name} gained a skip or xfail after the red run")
    return problems


def plan_status(tid: str) -> str | None:
    """The status column of the task's row in docs/progress/PLAN.md, if it has one."""
    plan = ROOT / "docs" / "progress" / "PLAN.md"
    text = plan.read_text(encoding="utf-8") if plan.exists() else ""
    row = re.search(rf"^\|\s*\[{re.escape(tid)}\]\([^)]*\)\s*\|.*\|\s*(\w+)\s*\|\s*$", text, re.MULTILINE)
    return row.group(1) if row else None


def ast_hash(source: str) -> str:
    try:
        return sha(ast.dump(ast.parse(source)))
    except SyntaxError:
        return sha(source)


def snapshot_tests(tid: str, paths: Iterable[str]) -> dict[str, Any]:
    files = {}
    for path in sorted(paths):
        full = ROOT / path
        if full.is_file():
            source = full.read_text(encoding="utf-8")
            files[path] = {
                "hash": ast_hash(source),
                "functions": test_signature(source),
            }
    snap = {
        "task": tid,
        "at": now(),
        "files": files,
        "id": sha(json.dumps(files, sort_keys=True)),
    }
    write_json(state_path("snapshots", f"{tid}.json"), snap)
    return snap


def snapshot(tid: str) -> dict[str, Any] | None:
    return read_json(STATE / "snapshots" / f"{tid}.json")


# --- reviewers and secrets -------------------------------------------------------------------


def required_reviewers(files: Iterable[str]) -> list[str]:
    code = [f for f in files if not is_progress(f)]
    if not code:
        return []
    rules = policy()["reviewers"]
    needed = list(rules["always"])
    if any(matches(f, rules["security_paths"]) for f in code):
        needed.append(rules["security"])
    return needed


def find_secrets(text: str, generic: bool = True) -> list[str]:
    return [
        rule["name"]
        for rule in policy()["secrets"]
        if (generic or not rule.get("generic")) and re.search(rule["regex"], text)
    ]
