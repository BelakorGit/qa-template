#!/usr/bin/env python3
"""PreToolUse(Bash): refuse destructive git, skipped hooks, raw downloads, pip, reads of credential
files and shell writes to guardrail or task files, and keep the reviewers and the verifier to their
read-only command lists.

A command is judged as the shell would run it: line continuations joined, quoted text and heredoc
bodies kept with the command that owns them, and the code passed to `sh -c`, fed to a shell heredoc
or run by `$(...)` checked as a command too. A heredoc that is only data, such as notes written to a
scratch file, isn't read as commands. git commands are read from the words git would get.
"""

from __future__ import annotations

import itertools
import os
import re
from pathlib import Path
from typing import Any

from _lib import (
    OUTPUT_REDIRECT,
    Segment,
    argv,
    branch,
    commit_flag_problems,
    decide,
    git_calls,
    join_continuations,
    policy,
    read_event,
    rel,
    sets_a_hook,
    shell_words,
    split_shell,
    substitutions,
    words,
)

SEPARATORS = re.compile(r"\s*(?:&&|\|\||;|\|&?|\n)\s*")
SHELL = re.compile(r"^(?:\S*/)?(?:ba|z|da|k)?sh$")
QUOTED_HINT = (
    " This guard also matches quoted text, such as a search pattern. If you were only searching, "
    "search for a shorter fragment that isn't a whole command."
)
# The commit gate runs only for a command that Claude Code sees as `git commit`, so a commit has to look like one.
# It also looks at the repository before the command runs, so nothing else may run in the same command: a
# `git add` inside `sh -c`, an alias or a function would stage what it never saw.
COMMIT_PLAINLY = (
    'Run git commit as a Bash command of its own, such as `git commit -m "<message>"`: the commit gate checks '
    "the repository before the command runs, so nothing in the same command may change what the commit takes. "
    "So no other command before or after it (no ;, &&, || or |), nothing before git (no VAR=value or a wrapper "
    "such as time or env), no git option or alias before commit, no line break between git and commit, no "
    "redirection into the repository, and not inside a subshell, a group, $(...), a heredoc or interpreter code."
)
HOOK_SETTINGS = (
    "Never change, switch off or remove a git hook that git config holds, such as prek's "
    "hook.prek-managed-pre-commit, or set one for a single command with -c: the git hooks are part of the gate. "
    "A person installs them with `just setup`."
)
# `git commit` in interpreter code, such as subprocess.run(["git", "commit", ...])
COMMIT_IN_CODE = re.compile(r"\bgit\b[\s\"',\[\]]*commit\b")


def segments(command: str) -> list[str]:
    """Line by line, the strict split the read-only agents' allow-lists use."""
    return [s.strip() for s in SEPARATORS.split(command) if s.strip()]


def pipelines(segments: list[Segment]) -> list[list[Segment]]:
    groups: list[list[Segment]] = [[]]
    for seg in segments:
        groups[-1].append(seg)
        if seg[2] not in ("|", "|&"):
            groups.append([])
    return [g for g in groups if g]


def runs_code(head: str, body: str, fed: bool) -> bool:
    """The segment runs interpreter code from its arguments, a heredoc or the pipe feeding it."""
    rules = policy()["bash"]
    flat = head.replace("\n", " ")
    if any(re.search(rx, flat) for rx in rules["inline_code"]):
        return True
    argv = [w for w in words(head) if not re.fullmatch(r"\w+=.*", w)]
    while argv[:2] == ["uv", "run"] or (argv and argv[0] in ("env", "exec", "nohup", "time")):
        argv = argv[2:] if argv[:2] == ["uv", "run"] else argv[1:]
        while argv and argv[0].startswith("-"):
            argv = argv[1:]
    return (
        bool(argv)
        and bool(re.fullmatch(rules["interpreters"], argv[0]))
        and (len(argv) == 1 or argv[1] == "-")
        and bool(body or fed)
    )


def secret_file(command: str, depth: int = 0) -> str | None:
    """A credential file the command names: a path word, or a path inside code it runs."""
    rules = policy()["bash"]
    for group in pipelines(split_shell(command)[0]):
        text = "\n".join(head + "\n" + body for head, body, _ in group)
        for k, (head, body, _) in enumerate(group):
            for word in words(head):
                for part in re.split(r"[=:]", word):
                    path = part.strip("$()'\"`<>;,").removeprefix("./")
                    if any(re.search(rx, path) for rx in rules["secret_files"]) and not any(
                        re.search(rx, path) for rx in rules["secret_files_allow"]
                    ):
                        return path
            for code in inner_shell_code(head, body):
                if depth < 3 and (hit := secret_file(code, depth + 1)):
                    return hit
            if runs_code(head, body, k > 0) and (hit := re.search(rules["secret_text"], text)):
                return hit.group(0)
    return None


def inner_shell_code(head: str, body: str) -> list[str]:
    """The code a shell segment runs: its `-c` string or the heredoc it reads."""
    argv = words(head)
    for k, word in enumerate(argv):
        if SHELL.match(word):
            rest = argv[k + 1 :]
            for j, flag in enumerate(rest):
                if flag.startswith("-") and "c" in flag.lstrip("-") and j + 1 < len(rest):
                    return [rest[j + 1]]
            return [body] if body else []
    return []


def protected_target(target: str) -> bool:
    """A file a redirect would write that is protected: inside a protected folder, or a file with a
    protected name anywhere in the repository, such as a pytest.ini next to some tests (ADR 0024)."""
    path = rel(os.path.expandvars(os.path.expanduser(target)))
    if Path(path).is_absolute():
        return False  # outside the repository, such as a scratch file in the temp folder
    name = path.rsplit("/", 1)[-1]
    return any(
        path == p.rstrip("/") or path.startswith(p) or ("/" not in p and name == p)
        for p in policy()["bash"]["protected"]
    )


def protected_write(command: str, depth: int = 0) -> bool:
    rules = policy()["bash"]
    protected = rules["protected"]
    if any(protected_target(target) for target in redirect_targets(command)):
        return True
    parsed = split_shell(command)[0]
    for seg in segments("\n".join(head for head, _, _ in parsed)):  # heredoc data isn't a command
        if any(re.search(rx, seg) for rx in rules["write_commands"]) and any(p in seg for p in protected):
            return True
    for group in pipelines(parsed):
        text = "\n".join(head + "\n" + body for head, body, _ in group)
        for k, (head, body, _) in enumerate(group):
            flat = head.replace("\n", " ")
            if any(re.search(rx, flat) for rx in rules["write_commands"]) and any(p in head for p in protected):
                return True
            inner = inner_shell_code(head, body)
            if inner:
                if depth < 3 and any(protected_write(code, depth + 1) for code in inner):
                    return True
            elif runs_code(head, body, k > 0) and any(p in text for p in protected):
                return True
    return False


def redirect_targets(command: str, depth: int = 0) -> list[str]:
    """The files the command's redirections write: `>`, `>>`, `>|`, `&>`, `<>`, also after a file descriptor such
    as `2>`, and `>&` to a file, but not a copy of a descriptor such as `2>&1`. Inside `$(...)` too."""
    targets: list[str] = []
    for head, _body, _sep in split_shell(command)[0]:
        found = shell_words(head)
        for word, target in itertools.pairwise(found):
            if not word.op or target.op or not OUTPUT_REDIRECT.fullmatch(word.text):
                continue
            if word.text.endswith(">&") and re.fullmatch(r"\d+-?|-", target.text):
                continue
            targets.append(target.text.removeprefix("./"))
        if depth < 3:
            for code in substitutions(head):
                targets += redirect_targets(code, depth + 1)
    return targets


def alone(command: str) -> bool:
    """The commit is the whole command: nothing else in it runs before, after or beside the commit, and no
    redirection writes a file of the repository, which `git commit -a` would then take as it is."""
    joined = join_continuations(command)
    parsed = [(head, body) for head, body, _ in split_shell(joined)[0] if head.strip() or body]
    if len(parsed) != 1 or parsed[0][1]:
        return False
    return all(Path(rel(os.path.expandvars(os.path.expanduser(t)))).is_absolute() for t in redirect_targets(joined))


def git_problem(command: str, depth: int = 0) -> str | None:
    """Why a git command in this command may not run, read from the words the shell would pass to git.

    Refused: the subcommands in policy.toml `git_refused`, which commit without the pre-commit hook; a commit
    that isn't a plain `git commit` as the whole command, since the commit gate wouldn't see it or what runs
    with it; and -n, --no-verify or --amend on it.
    """
    refused = policy()["bash"]["git_refused"]
    for group in pipelines(split_shell(command)[0]):
        text = "\n".join(head + "\n" + body for head, body, _ in group)
        for k, (head, body, _) in enumerate(group):
            for code in (*inner_shell_code(head, body), *substitutions(head)):
                if depth < 3 and (problem := git_problem(code, depth + 1)):
                    return problem
            if runs_code(head, body, k > 0) and COMMIT_IN_CODE.search(text):
                return COMMIT_PLAINLY
            for call in git_calls(head):
                if call.sub.startswith("!"):  # a shell alias: its code runs as a command of its own
                    if depth < 3 and (problem := git_problem(call.sub[1:], depth + 1)):
                        return problem
                elif call.sub in refused:
                    return (
                        f"`git {call.sub}` makes or rewrites commits without the pre-commit hook and the commit "
                        "gate. Each task is one new commit through the gate; ask the person if it's really needed."
                    )
                elif sets_a_hook(call):
                    return HOOK_SETTINGS
                elif call.sub == "commit":
                    if depth or not call.plain or not alone(command):
                        return COMMIT_PLAINLY
                    if problems := commit_flag_problems(argv(call.args)):
                        return problems[0]
    return None


def commands_text(command: str) -> str:
    """The command without the heredoc bodies that are only data, such as `cat > notes.md <<EOF`.

    A heredoc fed to a shell or an interpreter is code and stays in.
    """
    parsed = split_shell(command)[0]
    if not any(body for _, body, _ in parsed):
        return command
    kept = []
    for group in pipelines(parsed):
        for k, (head, body, sep) in enumerate(group):
            code = bool(inner_shell_code(head, body)) or runs_code(head, body, k > 0)
            kept.append(head + ("\n" + body if body and code else "") + ("" if sep == "\n" else f" {sep} "))
    return "\n".join(kept)


def in_quotes(spans: list[tuple[int, int]], pos: int) -> bool:
    return any(start < pos <= end for start, end in spans)


def check(event: dict[str, Any]) -> tuple[str, str] | None:
    raw = (event.get("tool_input") or {}).get("command", "")
    command = join_continuations(raw)
    agent = event.get("agent_type") or ""
    rules = policy()["bash"]
    if path := secret_file(command):
        return "deny", (
            f"`{path}` holds credentials, and no command may read it. If the task needs a value from "
            "it, ask the person; for the variable names, read .env.example."
        )
    if agent in policy()["agents"]["readonly"]:
        allowed = rules["verifier_allow"] if agent == "verifier" else rules["readonly_allow"]
        for seg in segments(command):
            if re.search(rules["readonly_forbid"], seg) or not any(re.search(rx, seg) for rx in allowed):
                return "deny", (
                    f"{agent} only reads and runs its checks; `{seg[:80]}` is not on its list "
                    "in policy.toml [bash]. Report what you need instead of doing it."
                )
        return None
    spans = split_shell(command)[1]
    text = commands_text(command)
    for rule in rules["deny"]:
        if match := re.search(rule["regex"], text):
            quoted = text == command and in_quotes(spans, match.start())
            return "deny", rule["why"] + (QUOTED_HINT if quoted else "")
    if problem := git_problem(raw):  # the raw command, so a word still knows the line it is on
        return "deny", problem
    for target in redirect_targets(command):
        if protected_target(target):
            return "deny", (
                f"Shell writes to {target} are refused. Edit it with Edit or Write, so the change "
                "is checked and a person approves it."
            )
    if protected_write(command):
        return "deny", (
            "Shell commands may not change guardrail or task files (policy.toml [bash] protected), "
            "including through code run by python, a shell or another interpreter. Use Edit or Write, "
            "so the change is checked and a person approves it."
        )
    if re.match(r"git\s+push\b", command.strip()) and branch() in ("main", "master"):
        return (
            "deny",
            "You are on main. Push a task branch, and let a person merge the pull request.",
        )
    return None


if __name__ == "__main__":
    verdict = check(read_event())
    if verdict:
        decide(*verdict)
