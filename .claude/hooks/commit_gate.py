#!/usr/bin/env python3
"""PreToolUse(Bash, if `git commit *`): the definition of done for one task.

By hand, `python3 .claude/hooks/commit_gate.py --check "<commit message>"` says what it would refuse. Only the hooks
store the records it reads, so for an agent without them it passes only a commit that changes nothing outside
docs/progress/ (AGENTS.md).
"""

from __future__ import annotations

import functools
import re
import shlex
import sys

from _lib import (
    GAINED_SKIP,
    NAME_THE_SKIP,
    ROOT,
    SERIOUS,
    START_TASK,
    STATE,
    active_task,
    ast_hash,
    branch,
    branch_task,
    change_hash,
    changed_files,
    changed_since_red,
    commit_flag_problems,
    decide,
    file_at,
    git,
    git_calls,
    has_head,
    is_approved,
    is_test_path,
    join_continuations,
    load_task,
    plan_status,
    policy,
    read_event,
    read_json,
    records,
    required_reviewers,
    runs_commit,
    sandbox_standins,
    shell_words,
    skips_the_plan_names,
    snapshot,
    split_shell,
    staged_standins,
    task_problem,
    test_signature,
    weakened,
)
from _lib import argv as words_of

NEEDS_MESSAGE = (
    "-F",
    "--file",
    "-e",
    "--edit",
    "-t",
    "--template",
    "-c",
    "-C",
    "--reuse-message",
    "--reedit-message",
)


def parse_commit(segment: str) -> tuple[str | None, bool, list[str]]:
    """Read one `git commit ...` command: (message, stages tracked changes, problems).

    The first -m is the subject the gate checks; later ones are body paragraphs, as git joins them.
    """
    try:
        shlex.split(segment)  # a quote left open: the shell wouldn't run it either
    except ValueError:
        return (
            None,
            False,
            ["The gate could not read this command; commit with -m '<message>'."],
        )
    # The words git gets, without redirections: the phase 0 gate's second round found `2>&1` taken for a path.
    argv = words_of(shell_words(segment))
    while argv and re.fullmatch(r"\w+=.*", argv[0]):
        argv.pop(0)
    if len(argv) < 2 or argv[0] != "git" or argv[1] != "commit":
        return (
            None,
            False,
            ["Run `git commit` directly, without git options before `commit`."],
        )
    # -n, --no-verify, --amend, paths and the options that commit other content, also shortened or in a group
    args, parts, stage_all, problems = argv[2:], [], False, commit_flag_problems(argv[2:])
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--":
            break
        if arg in ("-m", "--message"):
            if i + 1 < len(args):
                parts.append(args[i + 1])
            i += 2
            continue
        if arg.startswith("--message="):
            parts.append(arg.split("=", 1)[1])
        elif arg.startswith("-m") and len(arg) > 2:
            parts.append(arg[2:])
        elif arg == "--all":
            stage_all = True
        elif arg in NEEDS_MESSAGE or arg.startswith(("--file=", "--template=")):
            problems.append("Pass the message with -m, so the gate can read it.")
        elif re.fullmatch(r"-[a-zA-Z]\S*", arg):  # a group of short options, such as -am or -anm
            for pos in range(1, len(arg)):
                flag, rest = arg[pos], arg[pos + 1 :]
                stage_all = stage_all or flag == "a"
                if flag in "mFCct":  # takes a value: the rest of the group, or the next word
                    value = rest or (args[i + 1] if i + 1 < len(args) else None)
                    if flag != "m":
                        problems.append("Pass the message with -m, so the gate can read it.")
                    elif value is not None:
                        parts.append(value)
                    i += 0 if rest else 1
                    break
                if flag in "uS":  # an optional value, only ever attached
                    break
                if flag == "e":
                    problems.append("Pass the message with -m, so the gate can read it.")
        i += 1
    message = "\n\n".join(parts) if parts else None  # git joins -m values as paragraphs
    return message, stage_all, problems


def unstaged_paths(stage_all: bool) -> list[str]:
    found = []
    standins, staged = set(sandbox_standins()), set(staged_standins())
    for line in git("status", "--porcelain", "--untracked-files=all").splitlines():
        xy, path = line[:2], line[3:]
        if (xy == "??" and path in standins) or path in staged:
            continue  # a staged stand-in has its own message, with the opposite advice
        if xy == "??" or (xy[1] not in " ?" and not stage_all):
            found.append(path)
    return found


def task_identity(tid: str) -> list[str]:
    """The task the message names must be the one everything else is for: the active task, and the branch's.

    The phase 0 gate found that the gate took the task from the message alone, so a commit could name a task whose
    plan, tests and records were not the ones of the change. The records are checked against the task too, in gate().
    """
    problems = []
    active, named = active_task(), branch_task()
    if active and active != tid:
        problems.append(
            f"The message names {tid}, but the active task is {active}: name the task the change is for, or the "
            f"person starts {tid} by {START_TASK.format(tid)}."
        )
    if named and named != tid:
        problems.append(f"The message names {tid}, but the branch {branch()} is for {named}.")
    # Only with the hooks is there an active task: an agent without them commits on task/<id> by hand (AGENTS.md).
    if active and not problems and (problem := task_problem()):
        problems.append(problem)
    return problems


def gate(
    message: str | None,
    problems: list[str],
    stage_all: bool = False,
    staged_by_command: bool = False,
) -> list[str]:
    rules = policy()
    problems = list(problems)
    first = (message or "").strip().splitlines()[0] if (message or "").strip() else ""
    match = re.match(rules["commit"]["message"], first)
    if not match:
        got = f"; got {first[:80]!r}" if first else ""
        return [
            *problems,
            (
                "Name the task in a conventional commit, e.g. "
                f'`git commit -m "feat(kernel): settings sources [P0-04]"`{got}.'
            ),
        ]
    tid = match.group("task")
    if not load_task(tid):
        return [*problems, f"There is no task file docs/progress/tasks/{tid}.md."]
    problems += task_identity(tid)
    if staged := staged_standins():
        problems.append(
            "Empty placeholders of the sandbox are staged; they are no part of the task. "
            f"Unstage them: `git reset -- {' '.join(staged)}`"
        )
    if staged_by_command:
        problems.append(
            "Run `git add` and `git commit` as two commands: the gate runs before the command, so it can't see what "
            "that `git add` will stage."
        )
    elif missing := unstaged_paths(stage_all):
        problems.append(
            "Stage every change first, by name (`git add <file> ...`; `git add -A` trips over the sandbox's "
            "placeholders): one task, one commit. Not staged: " + ", ".join(missing[:5])
        )
    status = str((load_task(tid) or {}).get("status", "")).strip()
    if (row := plan_status(tid)) and (row == "done") != (status == "done"):
        problems.append(f"docs/progress/PLAN.md says {tid} is {row}, but its task file says {status}; make them agree.")
    files = changed_files()
    if not files:
        return problems  # bookkeeping only, such as marking a task BLOCKED

    if not is_approved(tid):
        problems.append(f"A person hasn't approved {tid}'s current plan; they type `approve {tid}`.")
    diff = change_hash()
    found = records(diff)
    verify = found.get("verify-run") or {}
    if verify.get("status") != "pass":
        problems.append(f"No passing `just verify` for this exact diff ({diff}); run it after the last change.")
    elif verify.get("task") != tid:
        problems.append(
            f"The passing `just verify` for this diff ran for {verify.get('task')}, not {tid}; run it again."
        )
    for reviewer in required_reviewers(files):
        record = found.get(reviewer)
        if not record:
            problems.append(f"No {reviewer} record for this diff ({diff}); review again after the last change.")
            continue
        if record.get("task") != tid:
            problems.append(f"The {reviewer} record for this diff was filed under {record.get('task')}, not {tid}.")
            continue
        serious = [f for f in record.get("findings", []) if f.get("severity") in SERIOUS]
        if serious or record.get("verdict") not in ("pass", "pass_with_minors"):
            problems.append(
                f"{reviewer} left {len(serious)} blocker or major finding(s) open: "
                + "; ".join(f"{f.get('file')}:{f.get('line')} {str(f.get('message'))[:70]}" for f in serious[:3])
            )

    accepted = skips_the_plan_names(tid)
    snap = snapshot(tid)
    if any(f.endswith(".py") and not is_test_path(f) for f in files) and not snap:
        problems.append(f"Python code changed, but the test-writer wrote no tests for {tid}.")
    if snap:
        red = read_json(STATE / "red" / f"{tid}.json") or {}
        if red.get("snapshot") != snap.get("id"):
            if not red.get("tests"):
                problems.append(
                    "The test-writer's tests were never shown failing before the code existed; "
                    "run `just verify red` right after the test-writer."
                )
            elif unseen := changed_since_red(
                red["tests"], snap.get("files", {}), accepted, red.get("unrun"), red.get("scaffolds")
            ):
                problems.append(
                    "Tests changed after the red run in ways it never saw: "
                    + "; ".join(unseen[:5])
                    + ". A new or rewritten test must be shown failing before the code exists; ask the person how."
                )
        for path, info in snap.get("files", {}).items():
            full = ROOT / path
            if not full.exists():
                problems.append(f"{path}, written by the test-writer, was deleted.")
            elif ast_hash(full.read_text(encoding="utf-8")) != info.get("hash"):
                problems.append(f"{path} changed after the test-writer wrote it; send it back to the test-writer.")
    if has_head():
        for path in (f for f in files if f.endswith(".py") and is_test_path(f)):
            before = file_at("HEAD", path)
            if before is not None:
                full = ROOT / path
                after = full.read_text(encoding="utf-8") if full.exists() else ""
                named = functools.partial(accepted, path)
                problems += [f"{path}: {p}" for p in weakened(test_signature(before), test_signature(after), named)]
    if any(GAINED_SKIP in p for p in problems):
        problems.append(NAME_THE_SKIP)

    log = ROOT / rules["paths"]["log"]
    if tid not in (log.read_text(encoding="utf-8") if log.exists() else ""):
        problems.append(f"Add {tid}'s line to docs/progress/LOG.md before committing.")
    return problems


USAGE = 'usage: python3 .claude/hooks/commit_gate.py --check "<commit message>"'


def main() -> None:
    if sys.argv[1:2] == ["--check"] and (len(sys.argv) < 3 or not sys.argv[2].strip()):
        print(USAGE, file=sys.stderr)
        sys.exit(2)
    if len(sys.argv) == 1 and sys.stdin.isatty():
        print(USAGE + "\n(With no arguments it is a hook and reads Claude Code's JSON from stdin.)", file=sys.stderr)
        sys.exit(2)
    if len(sys.argv) >= 3 and sys.argv[1] == "--check":
        problems = gate(sys.argv[2], [])
        print("commit gate: pass" if not problems else "commit gate: refused\n- " + "\n- ".join(problems))
        sys.exit(1 if problems else 0)
    command = join_continuations((read_event().get("tool_input") or {}).get("command", ""))
    staged_by_command = False
    for part in (head for head, _body, _sep in split_shell(command)[0]):
        # bash_guard refuses a commit with anything else in its command, an add inside `sh -c` or an alias too;
        # this says what to do instead when the add comes first, as it usually does.
        if any(call.sub in ("add", "stage") for call in git_calls(part)):
            staged_by_command = True
        if runs_commit(part):  # git's words, not text that only mentions git and commit
            message, stage_all, cmd_problems = parse_commit(part)
            problems = gate(message, cmd_problems, stage_all, staged_by_command)
            if problems:
                decide("deny", "Commit gate refused:\n- " + "\n- ".join(problems))


if __name__ == "__main__":
    main()
