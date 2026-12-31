#!/usr/bin/env python3
"""PreToolUse(Bash): refuse destructive git, skipped hooks, raw downloads, pip, reads of credential
files and shell writes to guardrail or task files, and keep the reviewers and the verifier to their
read-only command lists.

A command is judged as the shell would run it: line continuations joined, quoted text and heredoc
bodies kept with the command that owns them, and the code passed to `sh -c` or `eval`, fed to a shell
heredoc or run by `$(...)` checked as a command too. A heredoc that is only data, such as notes written
to a scratch file, isn't read as commands. git commands are read from the words git would get, so
`git -C . push --force` is a force push. A write is judged from the folders a `cd`, a `pushd` or git's
`-C` may have moved it to, and a path may be a shell pattern such as `.gith*`.
"""

from __future__ import annotations

import fnmatch
import itertools
import os
import re
from pathlib import Path
from typing import Any

from _lib import (
    NESTING,
    OUTPUT_REDIRECT,
    ROOT,
    GitCall,
    Segment,
    abbreviates,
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

# Also a single `&`, which runs the command before it in the background, but not the `&` of `2>&1` or `&>`
SEPARATORS = re.compile(r"\s*(?:&&|\|\||;|\|&?|(?<![<>&])&(?![>&])|\n)\s*")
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
# A git hook's setting in interpreter code, such as subprocess.run(["git", "config", "hook.x.enabled", "false"]):
# git config, or git's -c, and a key or section of hook or prek on the same line
HOOK_IN_CODE = re.compile(
    r"\bgit\b[\s\"',\[\]]*(-c\b|config\b)[^\n]*?[\s\"'\[,](hook|prek)(\.|[\s\"',\]]|$)", re.IGNORECASE
)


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


HERE: frozenset[str] = frozenset({""})  # the project folder, where every command starts
GLOB = re.compile(r"[*?[]")
# git subcommands that write the files their paths name
GIT_WRITES_PATHS = frozenset(("checkout", "restore", "rm", "mv"))


def resolve(folder: str, path: str) -> str:
    """A path as the project sees it: relative to the project inside it, absolute outside it."""
    expanded = os.path.expandvars(os.path.expanduser(path))
    return rel(os.path.normpath(os.path.join(ROOT, folder, expanded)))


def folders(parsed: list[Segment], start: frozenset[str] | None = HERE) -> list[frozenset[str] | None]:
    """Where each command may run: folders relative to the project ("" is the project itself, an absolute path lies
    outside it), or None once a cd or pushd went where the guard can't tell, such as `cd -` or `cd "$(...)"`.

    The phase 0 gate found that a `cd` into a protected folder wasn't followed, so `cd .claude/hooks && rm
    policy.toml` got through. A folder stays possible after a cd, as a subshell, a group or popd may come back to it.
    """
    current, found = start, []
    for head, _body, _sep in parsed:
        found.append(current)
        said = [w for w in words(head) if w not in ("(", "{", "!")]
        if said:
            said[0] = said[0].lstrip("({")
        if current is None or not said or said[0] not in ("cd", "pushd"):
            continue
        targets = [w for w in said[1:] if w == "-" or not w.startswith("-")]
        target = targets[0] if targets else "~"
        expanded = os.path.expandvars(os.path.expanduser(target))
        if target == "-" or re.search(r"[$`]", expanded):
            current = None
            continue
        current = current | {resolve(folder, target) for folder in current}
    return found


def names_protected(word: str, places: frozenset[str] | None) -> bool:
    """Whether a path in a command may stand for a protected file or folder, from any folder the command may run in,
    also as a shell pattern such as `.gith*`, and also a value after `=`, such as dd's `of=`. A relative path from a
    folder the guard can't tell may stand for anything."""
    candidates = {word, word.rsplit("=", 1)[-1]} - {""}
    if places is None:
        return any(not os.path.isabs(os.path.expanduser(c)) for c in candidates)
    for candidate in candidates:
        for folder in places:
            path = resolve(folder, candidate)
            if Path(path).is_absolute():
                continue
            if protected_target(path) or (GLOB.search(path) and pattern_reaches_protected(path)):
                return True
    return False


def pattern_reaches_protected(pattern: str) -> bool:
    """Whether a shell pattern of a path may match a protected file or folder, or something inside one."""
    parts = pattern.split("/")
    for entry in policy()["bash"]["protected"]:
        if "/" not in entry:  # a file of that name anywhere
            if fnmatch.fnmatchcase(entry, parts[-1]):
                return True
            continue
        names = entry.rstrip("/").split("/")
        if len(parts) >= len(names) and all(map(fnmatch.fnmatchcase, names, parts)):
            return True
    return False


def code_reaches_protected(text: str, places: frozenset[str] | None) -> bool:
    """Whether code run from these folders names a protected path, by its path from the project or from the folder."""
    protected = policy()["bash"]["protected"]
    if any(entry in text for entry in protected):
        return True
    if places is None:
        return True
    for folder in places - HERE:
        if Path(folder).is_absolute():
            continue
        for entry in protected:
            inside = folder == entry.rstrip("/") or folder.startswith(entry)
            below = entry.startswith(folder + "/") and entry[len(folder) + 1 :].rstrip("/") in text
            if inside or below:
                return True
    return False


def chdir(places: frozenset[str] | None, dirs: tuple[str, ...]) -> frozenset[str] | None:
    """The folders after git's `-C <path>` options, each relative to the one before."""
    for folder in dirs:
        expanded = os.path.expandvars(os.path.expanduser(folder))
        if places is None or re.search(r"[$`]", expanded):
            return None
        places = frozenset(resolve(place, folder) for place in places)
    return places


PROTECTED_WRITE = (
    "Shell commands may not change guardrail or task files (policy.toml [bash] protected), including through code "
    "run by python, a shell or another interpreter, or after a cd. Use Edit or Write, so the change is checked and a "
    "person approves it."
)
LOST_FOLDER = (
    "After a cd or pushd the guard can't follow, such as `cd -` or `cd \"$(...)\"`, it can't tell what a write "
    "changes. Write with paths from the project folder, or cd to a folder named in the command."
)


def protected_write(command: str, depth: int = 0, start: frozenset[str] | None = HERE) -> str | None:
    """Why the command may change a protected path, or None: by a redirection, a write command such as rm or cp,
    git's checkout, restore, rm or mv, or interpreter code, each judged from the folders it may run in."""
    rules = policy()["bash"]
    protected = rules["protected"]
    parsed = split_shell(command)[0]
    places = folders(parsed, start)
    why = LOST_FOLDER if None in places else PROTECTED_WRITE
    for (head, _body, _sep), where in zip(parsed, places, strict=True):
        if any(names_protected(target, where) for target in redirect_targets(head)):
            return why
        flat = head.replace("\n", " ")
        if any(re.search(rx, flat) for rx in rules["write_commands"]) and any(entry in head for entry in protected):
            return PROTECTED_WRITE
        for seg in segments(head):  # the strict split; a heredoc body is data, not a command
            if any(re.search(rx, seg) for rx in rules["write_commands"]) and any(
                names_protected(word, where) for word in words(seg)[1:]
            ):
                return why
        for call in git_calls(head):
            if call.sub in GIT_WRITES_PATHS:
                moved = chdir(where, call.chdir)
                if any(names_protected(arg, moved) for arg in argv(call.args) if not arg.startswith("-")):
                    return LOST_FOLDER if moved is None else PROTECTED_WRITE
    k = 0
    for group in pipelines(parsed):
        text = "\n".join(head + "\n" + body for head, body, _ in group)
        for j, (head, body, _) in enumerate(group):
            where, k = places[k], k + 1
            inner = inner_shell_code(head, body)
            if inner and depth < NESTING:
                for code in inner:
                    if found := protected_write(code, depth + 1, where):
                        return found
            elif runs_code(head, body, j > 0) and code_reaches_protected(text, where):
                return why
    return None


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


# What the deny rules in policy.toml say, for the same commands read from git's own words
FORCE_PUSH = "No force push."
TO_MAIN = "Never push to main: push a task branch and let a person merge the pull request."
ON_MAIN = "You are on main. Push a task branch, and let a person merge the pull request."
EVERY_BRANCH = "Push one task branch by name: --all, --mirror and a bare `:` push main too."
DELETES = "Don't delete a branch on the remote; ask the person if it's really needed."
THROWS_AWAY = "That command throws work away. Ask the person to run it if it's really needed."
DISCARDS_ALL = "Don't discard every change at once; ask the person."
APPLIES = "Make changes with Edit or Write, so each one is checked: git apply writes files past the guards."
SUBSTITUTED_COMMIT = (
    "Write the commit message out: a $(...) or backquote in a git commit command runs before the commit, after the "
    "gate looked, and could stage other changes."
)
# Pathspecs that stand for every file
EVERY_FILE = frozenset((".", "./", ":/", ":/*", "*", ":(top)", ":(top)*"))


def prints_a_heredoc(code: str) -> bool:
    """Code that only prints a heredoc with a quoted delimiter, whose text the shell takes as it is, as in
    `git commit -m "$(cat <<'EOF' ... EOF)"`: it runs nothing else."""
    parsed = split_shell(code)[0]
    return len(parsed) == 1 and re.fullmatch(r"cat\s+<<-?\s*(['\"])[A-Za-z_][\w.-]*\1", parsed[0][0]) is not None


def short_flags(arg: str, takes_value: str = "") -> str:
    """The letters of a group of short options, such as `-uf`, up to the first that takes a value."""
    if not re.fullmatch(r"-[a-zA-Z0-9]+", arg):
        return ""
    letters = arg[1:]
    cut = next((k for k, letter in enumerate(letters) if letter in takes_value), len(letters))
    return letters[: cut + 1]


def positionals(args: list[str], with_value: tuple[str, ...] = (), short_values: str = "") -> list[str]:
    """The words that aren't options or their values; everything after `--` is one."""
    found, i = [], 0
    while i < len(args):
        arg = args[i]
        i += 1
        if arg == "--":
            return found + args[i:]
        if arg.startswith("--"):
            if "=" not in arg and abbreviates(arg, with_value, 4):
                i += 1
        elif arg.startswith("-") and len(arg) > 1:
            letters = short_flags(arg, short_values)
            if letters and letters[-1] in short_values and letters == arg[1:]:
                i += 1  # the value is the next word
        else:
            found.append(arg)
    return found


def push_problem(args: list[str]) -> str | None:
    """A force push, a push to main or of every branch, or a deletion on the remote, however it is spelled."""
    if branch() in ("main", "master"):
        return ON_MAIN
    for arg in args:
        if arg == "--":
            break
        if arg.startswith("--force") or abbreviates(arg, ("--force",), 5):
            return FORCE_PUSH
        if abbreviates(arg, ("--all", "--mirror"), 4):
            return EVERY_BRANCH
        if abbreviates(arg, ("--delete",), 4) or abbreviates(arg, ("--prune",), 5):
            return DELETES
        letters = short_flags(arg, "o")
        if "f" in letters:
            return FORCE_PUSH
        if "d" in letters:
            return DELETES
    for spec in positionals(args, ("--push-option", "--repo", "--receive-pack", "--exec"), "o"):
        if spec.startswith("+"):
            return FORCE_PUSH
        source, colon, target = spec.partition(":")
        if colon and not source:
            return DELETES if target else EVERY_BRANCH
        if re.fullmatch(r"(refs/heads/)?(main|master)", target if colon else source):
            return TO_MAIN
    return None


def discard_problem(call: GitCall) -> str | None:
    """reset --hard, clean without a dry run, stash drop or clear, a forced checkout or switch, and a checkout or a
    restore of the working tree's every file, read from git's own words."""
    args = argv(call.args)
    letters = "".join(short_flags(a) for a in args if not a.startswith("--"))
    if call.sub == "reset" and any(abbreviates(a, ("--hard",), 3) for a in args):
        return THROWS_AWAY
    if call.sub == "clean" and not ("n" in letters or any(abbreviates(a, ("--dry-run",), 4) for a in args)):
        return THROWS_AWAY
    if call.sub == "stash" and positionals(args)[:1] in (["drop"], ["clear"]):
        return THROWS_AWAY
    if call.sub in ("checkout", "switch") and (
        "f" in letters or any(abbreviates(a, ("--force", "--discard-changes"), 4) for a in args)
    ):
        return THROWS_AWAY
    if call.sub in ("checkout", "restore"):
        staged_only = call.sub == "restore" and (
            ("S" in letters or any(abbreviates(a, ("--staged",), 4) for a in args))
            and not ("W" in letters or any(abbreviates(a, ("--worktree",), 4) for a in args))
        )
        if not staged_only and EVERY_FILE & set(positionals(args, ("--source", "--conflict"), "s")):
            return DISCARDS_ALL
    return None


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
            said = words(head)
            if said[:1] == ["eval"] and depth < NESTING and (problem := git_problem(" ".join(said[1:]), depth + 1)):
                return problem  # eval joins its words and runs them as a command
            if runs_code(head, body, k > 0) and HOOK_IN_CODE.search(text):
                return HOOK_SETTINGS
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
                elif call.sub == "apply":
                    return APPLIES
                elif call.sub == "push":
                    if problem := push_problem(argv(call.args)):
                        return problem
                elif problem := discard_problem(call):
                    return problem
                elif call.sub == "commit":
                    if depth or not call.plain or not alone(command):
                        return COMMIT_PLAINLY
                    if not all(map(prints_a_heredoc, substitutions(head))):
                        return SUBSTITUTED_COMMIT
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


RECIPE_ALONE = (
    "Run the recipe bare, as the whole command and as policy.toml [bash] verifier_allow writes it, such as "
    "`just check` or `just verify red`: no `2>&1`, no pipe and nothing before or after it. The Bash tool reports "
    "both output streams and the exit code itself; a pipe reports its last command's exit code instead, as the "
    "phase 0 gate's three runs of `just check` did, and record.py files a `just verify` result only from the bare "
    "recipe, which P0-14's red run with `2>&1` wasn't."
)


def readonly_refusal(command: str, allowed: list[str], forbid: str, depth: int = 0) -> str | None:
    """The first part of the command that a read-only agent may not run: a command off its list, or one that writes,
    also inside `$(...)`, `<(...)` or backquotes, which run as commands of their own (the phase 0 gate found that
    they, a single `&` and `git diff --output=` got past the list)."""
    for seg in segments(command):
        if re.search(forbid, seg) or not any(re.search(rx, seg) for rx in allowed):
            return seg
    for code in substitutions(command):
        if depth >= NESTING:
            return code
        if found := readonly_refusal(code, allowed, forbid, depth + 1):
            return found
    return None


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
    readonly = agent in policy()["agents"]["readonly"]
    if readonly:
        allowed = rules["verifier_allow"] if agent == "verifier" else rules["readonly_allow"]
        parts = segments(command)
        recipe = any(re.match(r"just\b", part) for part in parts)
        if agent == "verifier" and recipe and (len(parts) > 1 or not any(re.search(rx, parts[0]) for rx in allowed)):
            return "deny", RECIPE_ALONE
        if seg := readonly_refusal(command, allowed, rules["readonly_forbid"]):
            return "deny", (
                f"{agent} only reads and runs its checks; `{seg[:80]}` is not on its list "
                "in policy.toml [bash]. Report what you need instead of doing it."
            )
    spans = split_shell(command)[1]
    text = commands_text(command)
    for rule in rules["deny"]:
        if match := re.search(rule["regex"], text):
            quoted = text == command and in_quotes(spans, match.start())
            return "deny", rule["why"] + (QUOTED_HINT if quoted else "")
    if problem := git_problem(raw):  # the raw command, so a word still knows the line it is on
        return "deny", problem
    if readonly:
        return None  # its list lets it write nothing, and the write checks below would refuse its searches
    for target in redirect_targets(command):
        if protected_target(target):
            return "deny", (
                f"Shell writes to {target} are refused. Edit it with Edit or Write, so the change "
                "is checked and a person approves it."
            )
    if reason := protected_write(command):
        return "deny", reason
    return None


if __name__ == "__main__":
    verdict = check(read_event())
    if verdict:
        decide(*verdict)
