#!/usr/bin/env python3
"""PreToolUse(Bash, if `git commit *`): the definition of done for one task.

By hand, `python3 .claude/hooks/commit_gate.py --check "<commit message>"` says what it would refuse. Only the hooks
store the records it reads, so for an agent without them it passes only a commit that changes nothing outside
docs/progress/ (AGENTS.md).
"""

from __future__ import annotations

import functools
import itertools
import re
import sys

from _lib import (
    COMMIT_AS_WRITTEN,
    COMMIT_FORM,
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
    commit_as_written,
    commit_form,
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
    read_commit,
    read_event,
    read_json,
    records,
    required_reviewers,
    runs_commit,
    sandbox_standins,
    skips_the_plan_names,
    snapshot,
    split_shell,
    staged_standins,
    task_problem,
    test_signature,
    weakened,
)

# The characters git takes for blanks when it reads a message
GIT_BLANKS = " \t\r\n"


def parse_commit(segment: str) -> tuple[str | None, bool, list[str]]:
    """Read one `git commit ...` command: (message, stages tracked changes, problems).

    The first -m is the subject the gate checks; later ones are body paragraphs, as git joins them.
    """
    # The words git gets, read in the one form the guard reads the same way (ADR 0028): the phase 0 gate's second
    # round found `2>&1` taken for a path, and the third an unquoted $(cat <<'EOF' ...) that hid -n.
    argv = commit_form(segment)
    if argv is None:
        return None, False, [COMMIT_FORM]
    if not commit_as_written(segment):
        return None, False, [COMMIT_AS_WRITTEN]
    # The options, read by the one function the guard uses too: the fourth round found the gate's own loop taking
    # the `-a` of `--trailer -a` for --all
    parts, stage_all, problems = read_commit(argv[2:])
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
    # git's subject is the first paragraph, its lines joined by a space: it ends at a blank line, a line of git's
    # blanks, which are space, tab, carriage return and newline only, so a no-break space, vertical tab, form feed or
    # U+2028 is text to it (the sixth to eighth rounds). It has to be one line, as the first line is the subject to
    # GitHub and to `git log --oneline` alike.
    lines = (message or "").strip(GIT_BLANKS).split("\n")
    paragraph = [line.rstrip(GIT_BLANKS) for line in itertools.takewhile(lambda line: line.strip(GIT_BLANKS), lines)]
    first = " ".join(paragraph)
    match = re.match(rules["commit"]["message"], first) if len(paragraph) == 1 else None
    if not match:
        got = f"; got {first[:80]!r}" if first else ""
        one_line = ", on one line with a blank line after it" if len(paragraph) > 1 else ""
        return [
            *problems,
            (
                "Name the task in a conventional commit, e.g. "
                f'`git commit -m "feat(kernel): settings sources [P0-04]"`{one_line}{got}.'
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
    raw = (read_event().get("tool_input") or {}).get("command", "")
    parts = [head for head, _body, _sep in split_shell(join_continuations(raw))[0]]
    staged_by_command = False
    for part in parts:
        # bash_guard refuses a commit with anything else in its command, an add inside `sh -c` or an alias too;
        # this says what to do instead when the add comes first, as it usually does.
        if any(call.sub in ("add", "stage") for call in git_calls(part)):
            staged_by_command = True
        if runs_commit(part):  # git's words, not text that only mentions git and commit
            # The commit as written, as bash_guard reads it: the fifth round of the phase 0 gate found that joining
            # lines first took the backslash at a message line's end out, where git keeps it
            message, stage_all, cmd_problems = parse_commit(raw if len(parts) == 1 else part)
            problems = gate(message, cmd_problems, stage_all, staged_by_command)
            if problems:
                decide("deny", "Commit gate refused:\n- " + "\n- ".join(problems))


if __name__ == "__main__":
    main()
