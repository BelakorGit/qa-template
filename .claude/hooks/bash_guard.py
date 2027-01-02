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
import glob
import itertools
import os
import re
import shlex
import tempfile
from collections.abc import Iterable
from functools import cache
from pathlib import Path
from typing import Any

from _lib import (
    ASSIGNMENT,
    COMMIT_AS_WRITTEN,
    COMMIT_FORM,
    NESTING,
    OUTPUT_REDIRECT,
    ROOT,
    TOPLEVEL,
    GitCall,
    Segment,
    abbreviates,
    argv,
    branch,
    commit_as_written,
    commit_flag_problems,
    commit_form,
    decide,
    git,
    git_calls,
    hidden_git_commit,
    join_continuations,
    policy,
    read_event,
    rel,
    sets_a_hook,
    shell_words,
    split_shell,
    substitution_spans,
    substitutions,
    unclosed_heredoc,
    words,
)

# Also a single `&`, which runs the command before it in the background, but not the `&` of `2>&1` or `&>`
SEPARATORS = re.compile(r"\s*(?:&&|\|\||;|\|&?|(?<![<>&])&(?![>&])|\n)\s*")
SHELL = re.compile(r"^(?:\S*/)?(?:ba|z|da|k)?sh$")
# The third round of the phase 0 gate found that a `<<` the scanner took for a heredoc hid every later line, so a
# heredoc that never closes is refused rather than read as text to the end.
UNCLOSED_HEREDOC = (
    "A heredoc in this command never gets its delimiter line, has a delimiter other than a plain name such as EOF, "
    "'EOF' or \"EOF\", or has a line that starts with its delimiter and holds a `)`, where bash may end it inside "
    "$(...), so the guard can't tell where its text ends and the commands after it begin. End each heredoc with its "
    "delimiter alone on a line, or write the file with Write."
)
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


def secret_file(command: str, depth: int = 0, *, readonly: bool = False) -> tuple[str, bool] | None:
    """A credential file the command names, a path word or a path inside code it runs, and whether it is a process's
    file under /proc, or for reviewers and the verifier anything under /proc or /dev/fd (the person chose this after
    the eighth round of the phase 0 gate)."""
    rules = policy()["bash"]
    process = rules["readonly_process_files" if readonly else "process_files"]
    for group in pipelines(split_shell(command)[0]):
        text = "\n".join(head + "\n" + body for head, body, _ in group)
        for k, (head, body, _) in enumerate(group):
            said = words(head)
            searches, rg_globs = search_letters(said), rg_reads_globs(said)
            for at_word, word in enumerate(said):
                before = said[at_word - 1] if at_word else ""
                search, globs = searches[at_word], rg_globs[at_word]
                # a word's paths split at `=` and `:`, as in `--file=x` and `host:x`, but not at a colon before a
                # blank, which no list of paths holds, as in a message `secrets: mask them` (the eighth round, 57)
                for part in re.split(r"=|:(?![ \t\n])", word):
                    path = part.strip("()'\"`<>;,")
                    # also as the value after a short option's letters and digits, as in `grep -i3f.env.local x`
                    # (the fifth and seventh rounds), but not a search's text, such as git log's -S or pytest's -k,
                    # which are options without a value elsewhere, as in `file -kf.env.local` (the eighth)
                    tails, at = [], 2
                    while path.startswith("-") and at < len(path) and path[at - 1].isalnum():
                        if path[at - 1] in search:
                            break
                        tails.append(path[at:])
                        at += 1
                    is_glob = globs and (
                        before in ("-g", "--glob", "--iglob") or word.startswith(("--glob=", "--iglob="))
                    )
                    globbed = (
                        [path.removeprefix("-g")] if globs and path.startswith("-g") else [path] if is_glob else []
                    )
                    # rg's glob reads a hidden file that a leading * matches, as in `-g'*.env.local'`
                    globbed = [re.sub(r"^(\*\*/|[*?])+", "", project_path(g)) for g in globbed]
                    found = [(project_path(raw), raw) for raw in (path, *tails)] + [(g, g) for g in globbed]
                    for candidate, raw in found:
                        if any(re.search(rx, candidate) for rx in rules["secret_files"]) and not any(
                            re.search(rx, candidate) for rx in rules["secret_files_allow"]
                        ):
                            return candidate, False
                        # for reviewers and the verifier also as the machine resolves it, as /dev/stdin leads to /proc
                        seen = (candidate, real_path(raw)) if readonly else (candidate,)
                        if before not in FIND_PATTERNS and any(re.search(rx, c) for c in seen for rx in process):
                            return candidate, True
            # also in code that a substitution runs, as `eval` in `<(...)` does (the seventh round)
            for code in (*inner_shell_code(head, body), *substitution_codes(head)):
                if depth < 3 and (hit := secret_file(code, depth + 1, readonly=readonly)):
                    return hit
            if runs_code(head, body, k > 0) and (hit := re.search(rules["secret_text"], text)):
                return hit.group(0), False
    return None


def project_path(path: str) -> str:
    """A path as the project's root sees it: `$PWD`, `$(pwd)` and `~+` as the project's folder, a relative path
    joined to it and worked out by `resolved`, then relative to the project where it lies in it. The sixth to eighth
    rounds found `-f"$PWD"/secrets/key`, `docs/../secrets/key`, `//proc/self/environ`,
    `../../../../../proc/self/environ` and `/dev/fd/../environ` naming no file to the guard."""
    path = in_project(path)
    if "/" not in path and path != "..":
        return path
    full = resolved(os.path.join(ROOT, path))
    return os.path.relpath(full, ROOT) if full.startswith(f"{ROOT}/") else "." if full == str(ROOT) else full


def in_project(path: str) -> str:
    """A path with the project's folder for `$PWD`, `${PWD}`, `$CLAUDE_PROJECT_DIR`, `$(pwd)` or `~+` before a slash."""
    return re.sub(r"^(\$\{?(PWD|CLAUDE_PROJECT_DIR)\}?|\$\(pwd\)|~\+)(?=/)", str(ROOT), path).strip("$")


def resolved(path: str) -> str:
    """An absolute path with its `.`, `..` and doubled slashes worked out part by part, as the kernel does, where
    /dev/fd is a link to /proc/self/fd: a `..` after it leads to /proc/self, however the path gets there, as in
    `/dev//fd/..` or `/dev/../dev/fd/..`, which normpath took for /dev (found while fixing the eighth round)."""
    parts: list[str] = []
    for part in path.split("/"):
        if part == "..":
            parts = parts[:-1]
        elif part not in ("", "."):
            parts = ["proc", "self", "fd"] if [*parts, part] == ["dev", "fd"] else [*parts, part]
    return "/" + "/".join(parts)


def real_path(path: str) -> str:
    """A path as this machine resolves it, through every link, as /dev/stdin is /proc/self/fd/0; /proc where it
    can't, so that a reviewer's path that can't be resolved is refused."""
    try:
        return os.path.realpath(os.path.join(ROOT, in_project(path)))
    except (OSError, ValueError):
        return "/proc"


# Short options whose value is a search's text, not a file, for each program; git's depend on its subcommand
SEARCH_OPTIONS = {"pytest": "k", "grep": "e", "egrep": "e", "fgrep": "e", "rg": "e", "ugrep": "e", "sed": "e"}
GIT_SEARCH_OPTIONS = {"log": "SG", "diff": "SG", "show": "SG", "whatchanged": "SG", "rev-list": "SG", "grep": "e"}
# find's options whose value is a pattern to match, not a path to read, as in `find / -not -path "/proc/*"`
FIND_PATTERNS = frozenset(("-path", "-ipath", "-wholename", "-iwholename", "-name", "-iname", "-regex", "-iregex"))


def search_letters(said: list[str]) -> list[str]:
    """For each word, the short options that take a search's text in the programs before it, as `-S` in
    `git log -Ssecrets` or `-k` in `uv run pytest -kmask_secrets`, which the sixth round found refused. In
    `rg -Sf.env.local` or `file -k` they take none, so the `f` after them reads a file (the eighth round). Worked out
    in one pass: looking back from each word took the timing test's longest command four times as long."""
    count_from = [""] * (len(said) + 1)  # the letters that count from the word at each index on
    for j, word in enumerate(said):
        name = word.rsplit("/", 1)[-1]
        count_from[j + 1] += SEARCH_OPTIONS.get(name, "")
        if name == "git":
            i = j + 1
            while i < len(said) and said[i].startswith("-"):
                i += 2 if said[i] in ("-C", "-c", "--git-dir", "--work-tree", "--namespace") else 1
            if i < len(said):
                count_from[i + 1] += GIT_SEARCH_OPTIONS.get(said[i], "")
    letters, found = "", []
    for k in range(len(said)):
        letters = "".join(sorted(set(letters + count_from[k])))
        found.append(letters)
    return found


def rg_reads_globs(said: list[str]) -> list[bool]:
    """For each word, whether rg or ugrep runs before it, whose -g and --glob read the files a glob matches, a hidden
    one too: `rg -g'*.env.local' KEY` reads .env.local (the seventh round), while bash's `*` leaves a dot file out."""
    seen, found = False, []
    for word in said:
        found.append(seen)
        seen = seen or word.rsplit("/", 1)[-1] in ("rg", "ugrep")
    return found


def inner_shell_code(head: str, body: str) -> list[str]:
    """The code a shell segment runs: its `-c` string or the heredoc it reads, and the words `eval` joins and runs
    where it starts a command (the phase 0 gate's second round found that `eval` could write pyproject.toml, and the
    third that an `eval` anywhere in the words hid a shell's -c code, as in `bash -c '...' eval`)."""
    argv = words(head)
    codes = [" ".join(argv[k + 1 :]) for k, word in enumerate(argv) if word == "eval" and starts_a_command(argv, k)][:1]
    for k, word in enumerate(argv):
        if SHELL.match(word):
            rest = argv[k + 1 :]
            # -c in a group of short options, as in -ec; a long option such as --norc is none (the fourth round)
            code = next(
                (rest[j + 1] for j, flag in enumerate(rest[:-1]) if re.fullmatch(r"-[a-zA-Z]*c[a-zA-Z]*", flag)), None
            )
            codes += [code] if code is not None else [body] if body else []
            break
    return codes


def unreadable_heredoc(command: str, depth: int = 0) -> bool:
    """Whether a heredoc of the command, or of code it runs (a $(...) or backquotes, a shell's -c code or heredoc, or
    eval's words), never gets its delimiter line alone (unclosed_heredoc): a line such as `EOF)`, where bash 5.2 ends
    a heredoc inside $(...), hid a command inside backquotes or `bash -c` too."""
    if unclosed_heredoc(command):
        return True
    if depth >= NESTING:
        return False
    parsed = split_shell(command)[0]  # the heads, where a heredoc's text is left out: a quoted one runs nothing
    codes = [code for head, _body, _ in parsed for code in substitution_codes(head)]
    codes += [code for head, body, _ in parsed for code in inner_shell_code(head, body)]
    return any(unreadable_heredoc(code, depth + 1) for code in codes)


def substitution_codes(text: str) -> list[str]:
    """The code of each substitution in the text (substitutions), where arithmetic, as in $((1 << x)), is no code, but
    a $(...) in it is, as in $(( $(wc -l < f) + 1 )). Only `$((` can be arithmetic: backquotes and `<(...)` always
    hold code, as `` echo `(($GIT commit); true)` `` does, which was taken for arithmetic (found after the eighth
    round)."""
    codes: list[str] = []
    for start, end in substitution_spans(text):
        code = text[start:end]
        codes += substitution_codes(code) if text[start - 2 : start] == "$(" and arithmetic(code) else [code]
    return codes


def arithmetic(code: str) -> bool:
    """Whether a $(...)'s code is arithmetic, as `(1 << x)` of $((1 << x)) is: one pair of parentheses around it all."""
    depth = 0
    for k, c in enumerate(code):
        depth += {"(": 1, ")": -1}.get(c, 0)
        if depth == 0:
            return k > 0 and k == len(code) - 1
    return False


def protected_target(target: str, holds: bool = True) -> bool:
    """A file a redirect would write that is protected: inside a protected folder, or a file with a
    protected name anywhere in the repository, such as a pytest.ini next to some tests (ADR 0024).
    With holds, also a folder that holds one."""
    path = rel(os.path.expandvars(os.path.expanduser(target)))
    if Path(path).is_absolute():
        return False  # outside the repository, such as a scratch file in the temp folder
    name = path.rsplit("/", 1)[-1]
    return any(
        path == p.rstrip("/") or path.startswith(p) or ("/" not in p and name == p)
        for p in policy()["bash"]["protected"]
    ) or (holds and holds_protected(path))


def holds_protected(path: str) -> bool:
    """Whether a folder holds a protected file or folder, so that removing or moving it, or copying into it, may change
    one: docs holds docs/blueprint/, and a package's folder its pyproject.toml. The third round of the phase 0 gate
    found that `rm -rf docs` got through."""
    entries = policy()["bash"]["protected"]
    folder = path.rstrip("/")
    if folder in ("", ".") or any(entry.startswith(folder + "/") for entry in entries):
        return True
    names = {entry for entry in entries if "/" not in entry}
    return Path(ROOT, folder).is_dir() and any(tracked.rsplit("/", 1)[-1] in names for tracked in tracked_in(folder))


@cache
def tracked_in(folder: str) -> list[str]:
    return git("ls-files", "-z", "--", folder).split("\0")


HERE: frozenset[str] = frozenset({""})  # the project folder, where every command starts
# Words that may come before a command and leave it the same command: `then cd x` still changes the folder
LEADING_WORDS = frozenset(
    (
        "",
        "!",
        "if",
        "then",
        "else",
        "elif",
        "while",
        "until",
        "do",
        "time",
        "command",
        "builtin",
        "exec",
        "nohup",
        "eval",
    )
)
# A redirection with its target in one word, such as >/dev/null or 2>&1, and one whose target is the next word
REDIRECT_WORD = re.compile(r"\d*(?:&>>|&>|>>|>\||>&|<>|>|<)\S+")
BARE_REDIRECT = re.compile(r"\d*(?:&>>|&>|>>|>\||>&|<>|>|<)")
# What sends cd somewhere its words don't say: CDPATH, or an alias that holds a cd
UNFOLLOWED_CD = re.compile(r"\bCDPATH\b|\bexpand_aliases\b|\balias\b.*\b(cd|pushd|popd)\b", re.S)
PWD = re.compile(r"\$\{PWD\}|\$PWD(?![A-Za-z0-9_])")
GLOB = re.compile(r"[*?[]")
# git subcommands that write the files their paths name
GIT_WRITES_PATHS = frozenset(("checkout", "restore", "rm", "mv"))


def resolve(folder: str, path: str) -> str:
    """A path as the project sees it: relative to the project inside it, absolute outside it. $PWD and ~+ stand for
    the folder the command runs in, wherever a cd took it."""
    here = os.path.join(ROOT, folder)
    path = PWD.sub(lambda _match: here, path)
    if path == "~+" or path.startswith("~+/"):
        path = here + path[2:]
    expanded = os.path.expandvars(os.path.expanduser(path))
    return rel(os.path.normpath(os.path.join(ROOT, folder, expanded)))


def folders(parsed: list[Segment], start: frozenset[str] | None = HERE) -> list[frozenset[str] | None]:
    """Where each command may run: folders relative to the project ("" is the project itself, an absolute path lies
    outside it), or None once a cd or pushd went where the guard can't tell, such as `cd -` or `cd "$(...)"`.

    The phase 0 gate found that a `cd` into a protected folder wasn't followed, so `cd .claude/hooks && rm
    policy.toml` got through. A folder stays possible after a cd, as a subshell, a group or popd may come back to it.
    CDPATH, an alias or eval's code may send a cd anywhere, so after one the guard can't tell either.
    """
    current, found = start, []
    for head, _body, _sep in parsed:
        found.append(current)
        if current is None:
            continue
        said = [w.lstrip("({") for w in words(head)]
        if UNFOLLOWED_CD.search(head) or any(
            word == "eval" and starts_a_command(said, k) and re.search(r"\b(cd|pushd|popd)\b", " ".join(said[k + 1 :]))
            for k, word in enumerate(said)
        ):
            current = None
            continue
        at = next((k for k, word in enumerate(said) if word in ("cd", "pushd") and starts_a_command(said, k)), None)
        if at is None:
            continue
        targets = [w for w in said[at + 1 :] if w == "-" or not w.startswith("-")]
        target = closed_word(targets[0]) if targets else "~"  # `(cd packages)` goes to packages
        expanded = os.path.expandvars(os.path.expanduser(target))
        if target == "-" or re.search(r"[$`]", expanded):
            current = None
            continue
        current = current | {resolve(folder, target) for folder in current}
    return found


def starts_a_command(said: list[str], k: int) -> bool:
    """Whether the word at k is a command's name: the first word, or one after a keyword such as `then` or `do`, after
    `command`, `builtin`, `time` or `eval`, or after a case pattern such as `x)`, with any assignments such as `X=1`
    and options such as time's `-p` between. The second round of the phase 0 gate found that a cd after a keyword
    wasn't followed, and the third that one after `X=1` or `time -p` wasn't either."""
    j = k - 1
    while j >= 0:
        if (
            ASSIGNMENT.match(said[j])
            or (said[j].startswith("-") and said[j] != "-")
            or REDIRECT_WORD.fullmatch(said[j])
        ):
            j -= 1
        elif j >= 1 and BARE_REDIRECT.fullmatch(said[j - 1]):
            j -= 2  # a redirection's target, such as /dev/null in `> /dev/null cd docs`
        else:
            break
    opens = j >= 0 and said[j].endswith(("{", "("))  # a function's body or a group, as in `f(){ cd x; }`
    return j < 0 or opens or said[j] in LEADING_WORDS or re.fullmatch(r"[^$`]*\)", said[j]) is not None


def names_protected(
    word: str, places: frozenset[str] | None, known: Variables | None = None, holds: bool = True
) -> bool:
    """Whether a path in a command may stand for a protected file or folder, from any folder the command may run in,
    also as a shell pattern such as `.gith*`, and also a value after `=`, such as dd's `of=`. A relative path from a
    folder the guard can't tell may stand for anything. The values the command gives its own variables are put in,
    each one in turn."""
    candidates = {
        c
        for spelled in spellings(word, known or {})
        for variant in braces(spelled)
        for c in (variant, variant.rsplit("=", 1)[-1])
    } - {""}
    if places is None:
        return any(not os.path.isabs(os.path.expanduser(c)) for c in candidates)
    for candidate in candidates:
        for folder in places:
            path = resolve(folder, candidate)
            if Path(path).is_absolute():
                continue
            if protected_target(path, holds) or (GLOB.search(path) and pattern_reaches_protected(path, holds)):
                return True
    return False


Variables = dict[str, frozenset[str] | None]
NAMED = r"[A-Za-z_][A-Za-z0-9_]*"
AT_WORD = r"(?<![^\s;&|({`\"'])"  # where a word begins, also inside quotes, as eval's code may be
SETS = re.compile(AT_WORD + rf"({NAMED})(\[[^]]*\])?(\+?)=")
LOOPS = re.compile(AT_WORD + rf"(?:for|select)\s+({NAMED})\b(?:\s+in\b([^;&|\n]*))?")
READS = re.compile(AT_WORD + r"(?:read|mapfile|readarray|getopts|printf\s+-v)\b([^;&|\n]*)")
NAMEREF = re.compile(AT_WORD + r"(?:declare|typeset|local)\s+(?:-\w+\s+)*-\w*n")
MKTEMP = re.compile(r"([\"']?)\$\(\s*mktemp\b([^()$`;&|<>]*)\)\1(?=[\s;&|)]|$)")
TEMP_FOLDER = str(Path(tempfile.gettempdir(), "mktemp.XXXXXXXXXX"))  # stands for any path mktemp makes there
VARIABLE = re.compile(rf"\$\{{?({NAMED})")
# What a path may go through that the guard can't tell: a $(...), backquote or <(...), $OLDPWD or ~-, a positional
# parameter such as $1 or "$@", or ${...} with an operator, as ${x:-.claude} has
UNKNOWN = re.compile(rf"\$\(|`|[<>]\(|\$\{{?OLDPWD\b|(?:^|=)~-(?:/|$)|\$\{{?[0-9@*#!?$-]|\$\{{(?!{NAMED}\}})")
UNKNOWN_VALUE = (
    "The guard can't tell where this write goes: a path made by $(...), $1, $OLDPWD, ${...} with an operator, braces "
    "that make hundreds of words, or a variable set from a command, read or a loop over such words may stand for a "
    "protected file. Write with the path itself, or set the variable to a plain path in the same command."
)


def variables(command: str) -> Variables:
    """Every value each variable the command sets may hold, wherever in it the variable is set: a plain value, a path
    mktemp makes in the temp folder, or the words of a for loop, and the environment's value if it has one; None
    where the guard can't tell, as after read, `+=`, a nameref, an array or a $(...). The third round of the phase 0
    gate found that `f=.claude/settings.json; rm "$f"` got through."""
    found: dict[str, set[str] | None] = {}

    def add(name: str, values: Iterable[str] | None) -> None:
        if name not in found:
            found[name] = {os.environ[name]} if name in os.environ else set()
        current = found[name]
        found[name] = None if values is None or current is None else current | set(values)

    for match in SETS.finditer(command):
        add(match.group(1), None if match.group(2) or match.group(3) else assigned_value(command[match.end() :]))
    for match in LOOPS.finditer(command):
        add(match.group(1), None if match.group(2) is None else plain_words(match.group(2)))
    for match in READS.finditer(command):
        for name in re.findall(rf"(?<!\S)({NAMED})\b", match.group(1)):
            add(name, None)
    for match in re.finditer(rf"\$\{{({NAMED}):?=", command):  # ${f:=x} and ${f=x} set f as they expand
        add(match.group(1), None)
    if NAMEREF.search(command):
        return dict.fromkeys(found)
    return {name: None if values is None else frozenset(values) for name, values in found.items()}


def assigned_value(rest: str) -> list[str] | None:
    """The value an assignment gives, from the text after its `=`: plain text, environment variables put in, or a
    path mktemp makes in the temp folder; None for anything else."""
    if not rest or rest[0] in " \t\n;&|)":
        return [""]
    if rest[0] == "(":
        return None  # an array
    if temp := MKTEMP.match(rest):
        return [TEMP_FOLDER] if makes_temp(temp.group(2).split()) else None
    try:
        lexer = shlex.shlex(rest, posix=True, punctuation_chars=";&|()<>")
        lexer.whitespace_split = True
        value = next(iter(lexer), "")
    except ValueError:
        return None
    value = os.path.expandvars(value)
    return None if re.search(r"[$`]", value) else [value]


def plain_words(text: str) -> list[str] | None:
    """The words of a for loop's list, if none holds a $ or backquote."""
    said = words(text)
    return None if any(re.search(r"[$`]", word) for word in said) else said


def makes_temp(args: list[str]) -> bool:
    """Whether mktemp with these arguments makes its file or folder in the temp folder: no template, or one without a
    folder after -t or --tmpdir, and no -p naming a folder."""
    flags = [arg for arg in args if arg.startswith("-")]
    names = [arg for arg in args if not arg.startswith("-")]
    known = ("--directory", "--quiet", "--dry-run", "--tmpdir")
    if not all(re.fullmatch(r"-[dqut]+", flag) or flag in known for flag in flags):
        return False
    in_temp = any(flag == "--tmpdir" or (not flag.startswith("--") and "t" in flag) for flag in flags)
    return not names or (len(names) == 1 and "/" not in names[0] and in_temp)


def spellings(word: str, known: Variables) -> list[str]:
    """The word with the values the command gives its own variables put in, one spelling for each combination. A
    variable that neither the command nor the environment sets is empty, as in the shell: the phase 0 gate's third
    round found `rm -rf docs$unset` let through."""
    found = [word]
    for name in dict.fromkeys(VARIABLE.findall(word)):
        values = known.get(name)
        if name not in known and name not in os.environ and name not in ("PWD", "OLDPWD"):
            values = frozenset({""})
        if not values:
            continue
        pattern = re.compile(rf"\$\{{{name}\}}|\${name}(?![A-Za-z0-9_])")
        found = [pattern.sub(lambda _match, v=value: v, spelled) for spelled in found for value in sorted(values)]
    return found


def spelled(args: list[str], known: Variables) -> list[str]:
    """git's words with each spelling the command's variables give them, as `b=main; git push origin "HEAD:$b"` and
    `f=--hard; git reset $f` have: the third round of the phase 0 gate found both let through."""
    return [spelling for arg in args for spelling in spellings(arg, known)]


SPELLINGS = 256  # more combinations of the command's own variables in one path than the guard tries


def unknown_value(word: str, known: Variables) -> bool:
    """Whether a path goes through a value the guard can't tell, unless the text before it already lies outside the
    project, as /tmp/x.$$ does; also one with more combinations of values than the guard tries."""
    combinations = 1
    for name in dict.fromkeys(VARIABLE.findall(word)):
        combinations *= len(known.get(name) or ()) or 1
    has_braces = BRACE_LIST.search(word) or BRACE_RANGE.search(word)
    if combinations > SPELLINGS or (has_braces and braces(word) == [word]):
        return True
    starts = [match.start() for match in UNKNOWN.finditer(word)]
    starts += [
        match.start() for match in VARIABLE.finditer(word) if match.group(1) in known and known[match.group(1)] is None
    ]
    return bool(starts) and not outside(word[: min(starts)])


def outside(prefix: str) -> bool:
    """Whether every path that begins with this text lies outside the project: it names a folder, such as /tmp/, that
    neither holds the project nor lies in it."""
    expanded = os.path.expandvars(os.path.expanduser(prefix))
    if not os.path.isabs(expanded) or "$" in expanded:
        return False
    folder = Path(os.path.normpath(os.path.dirname(expanded)))
    return folder != ROOT and ROOT not in folder.parents and folder not in ROOT.parents


def pattern_reaches_protected(pattern: str, holds: bool = True) -> bool:
    """Whether a shell pattern of a path may match a protected folder or a folder above one, whether it is there or not,
    as `.gith*` and `d*` do, or matches a protected file or a folder that holds one where it is there. The shell puts
    in only what it finds, so `rm -rf build/*` is fine when build/ holds no pyproject.toml (the phase 0 gate's second
    round found that a bare `*` counted as every protected name)."""
    parts = pattern.split("/")
    for entry in policy()["bash"]["protected"]:
        names = entry.rstrip("/").split("/")
        if "/" in entry and all(map(fnmatch.fnmatchcase, names, parts)):
            return True
    return any(protected_target(rel(found), holds) for found in glob.glob(str(ROOT / pattern)))


BRACE_LIST = re.compile(r"\{([^{}]*,[^{}]*)\}")
BRACE_RANGE = re.compile(r"\{(-?\d+|[a-zA-Z])\.\.(-?\d+|[a-zA-Z])(?:\.\.(-?\d+))?\}")
BRACES = 256  # more words from one word's braces than the guard tries


def braces(word: str) -> list[str]:
    """The words the shell's brace expansion makes of a word: `{docs,build}` makes docs and build, and `.cl{a..z}ude`
    makes .claude among others. Past BRACES words the word stays as it is, and unknown_value refuses it. The third
    round of the phase 0 gate found that `rm -rf {.claude,x}` got through."""
    pending, found = [word], []
    while pending:
        current = pending.pop()
        listed, ranged = BRACE_LIST.search(current), BRACE_RANGE.search(current)
        match = min((m for m in (listed, ranged) if m), key=lambda m: m.start(), default=None)
        if match is None:
            found.append(current)
            continue
        head, tail = current[: match.start()], current[match.end() :]
        if match is listed:
            pending += [head + part + tail for part in match.group(1).split(",")]
        else:
            pending += [head + item + tail for item in brace_range(*match.groups())]
        if len(pending) + len(found) > BRACES:
            return [word]
    return found


def brace_range(first: str, last: str, step: str | None) -> list[str]:
    """The items of `{a..e}` or `{1..9..2}`."""
    by = abs(int(step)) if step and int(step) else 1
    if first.lstrip("-").isdigit() and last.lstrip("-").isdigit():
        lo, hi = int(first), int(last)
        items = range(lo, hi + 1, by) if lo <= hi else range(lo, hi - 1, -by)
        return [str(item) for item in itertools.islice(items, BRACES + 1)]  # `{1..1000000000}` builds no more
    if first.isalpha() and last.isalpha():
        lo, hi = ord(first), ord(last)
        items = range(lo, hi + 1, by) if lo <= hi else range(lo, hi - 1, -by)
        return [chr(item) for item in items]
    return [f"{{{first}..{last}}}"]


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
        if folder == TOPLEVEL and places is not None:
            places = HERE  # `git -C $(git rev-parse --show-toplevel)`, the project's folder (the seventh round)
            continue
        expanded = os.path.expandvars(os.path.expanduser(folder))
        if places is None or re.search(r"[$`]", expanded):
            return None
        places = frozenset(resolve(place, folder) for place in places)
    return places


PROTECTED_WRITE = (
    "Shell commands may not change guardrail or task files (policy.toml [bash] protected), or a folder that holds "
    "them, such as docs, including through code run by python, a shell or another interpreter, or after a cd. Use "
    "Edit or Write, so the change is checked and a person approves it."
)
LOST_FOLDER = (
    "After a cd or pushd the guard can't follow, such as `cd -` or `cd \"$(...)\"`, it can't tell what a write "
    "changes. Write with paths from the project folder, or cd to a folder named in the command."
)


XARGS = re.compile(r"(?<![^\s;&|({`])xargs\b(.*)", re.S)
# Programs that only read the paths they get, though their words, as in `grep -rn "rm -rf" docs`, match a write
# command's pattern; a redirection of theirs is judged on its own
READERS = frozenset(
    (
        "grep",
        "egrep",
        "fgrep",
        "rg",
        "ls",
        "cat",
        "head",
        "tail",
        "wc",
        "diff",
        "file",
        "stat",
        "tree",
        "echo",
        "printf",
        "jq",
        "git",
    )
)


def hollow(text: str, *, toplevel: bool = False) -> str:
    """The text with the code inside each substitution taken out, so `$(...)` stays as `$()`. protected_write judges
    that code on its own, where a heredoc in it is data, as a commit message in `$(cat <<'EOF' ...)` is. With
    `toplevel`, the project's folder, `$(git rev-parse --show-toplevel)`, stays, so git's `-C` can name it (the
    seventh round); only git's calls are read from that text, as its words hid the program after an assignment from
    it, as in `R=$(git rev-parse --show-toplevel) find -delete` (the eighth)."""
    for start, end in reversed(substitution_spans(text)):
        if not toplevel or text[start - 2 : end + 1] != TOPLEVEL:
            text = text[:start] + text[end:]
    return text


def closed_word(word: str) -> str:
    """A word without the `)` that closes a subshell, which stays on the last word: `(rm -rf docs)` gives `docs)`, and
    the fourth round of the phase 0 gate found it let through."""
    while word.endswith(")") and word.count(")") > word.count("("):
        word = word[:-1]
    return word


def command_word(said: list[str]) -> tuple[str, list[str]]:
    """The name of the program a command runs, after keywords such as `then` and assignments such as `X=1`, and the
    words it gets."""
    for k, word in enumerate(said):
        bare = word.lstrip("({")
        if bare in LEADING_WORDS or ASSIGNMENT.match(bare):
            continue
        return bare.rsplit("/", 1)[-1], said[k + 1 :]
    return "", []


PROGRAM_BY_NAME = (
    "Run git by its name to commit: not through a variable, $(...) or backquotes before `commit`, which the guard and "
    "the commit gate can't read, so a `$GIT commit` never reaches the gate (ADR 0028)."
)
NESTED_TOO_DEEP = "The guard reads $(...) only three deep, and this one goes deeper. Split the command up."
XARGS_WRITES = "xargs hands a write command paths the guard can't see. Name the paths in the command instead."


def protected_write(
    command: str, depth: int = 0, start: frozenset[str] | None = HERE, known: Variables | None = None
) -> str | None:
    """Why the command may change a protected path, or None: by a redirection, a write command such as rm or cp,
    git's checkout, restore, rm or mv, or interpreter code, each judged from the folders it may run in, with the
    values the command gives its own variables put in."""
    rules = policy()["bash"]
    protected = rules["protected"]
    parsed = split_shell(command)[0]
    places = folders(parsed, start)
    known = variables(command) if known is None else known
    why = LOST_FOLDER if None in places else PROTECTED_WRITE

    def judged(paths: Iterable[str], where: frozenset[str] | None, lost: str = why, holds: bool = True) -> str | None:
        for path in paths:
            if unknown_value(path, known):
                return UNKNOWN_VALUE
            if names_protected(path, where, known, holds):
                return lost
        return None

    for (head, _body, _sep), where in zip(parsed, places, strict=True):
        for code in substitutions(head):  # a $(...) runs its own commands, from this folder, and its cd moves only them
            if depth >= NESTING:
                return NESTED_TOO_DEEP
            if found := protected_write(code, depth + 1, where, known):
                return found
        outer = hollow(head)  # what runs here, without the substitutions just judged
        if found := judged(redirect_targets(outer), where):
            return found
        flat = outer.replace("\n", " ")
        if any(re.search(rx, flat) for rx in rules["write_commands"]) and any(entry in outer for entry in protected):
            return PROTECTED_WRITE
        for seg in segments(outer):  # the strict split; a heredoc body is data, not a command
            fed = XARGS.search(seg)
            if fed and any(re.search(rx, " " + fed.group(1)) for rx in rules["write_commands"]):
                return XARGS_WRITES
            said = [closed_word(word) for word in words(seg)]
            program, args = command_word(said)
            if program in READERS:
                continue  # only reads what it names, though `grep -rn install docs/*` matches a write command
            paths = said[1:]
            if program == "find" and (not args or args[0].startswith(("-", "(", "!"))):
                paths = [".", *paths]  # find with no folder named starts in the current one
            if any(re.search(rx, seg) for rx in rules["write_commands"]) and (found := judged(paths, where)):
                return found
        for call in git_calls(hollow(head, toplevel=True)):
            if call.sub in GIT_WRITES_PATHS:
                moved = chdir(where, call.chdir)
                said = argv(call.args)
                paths = [arg for arg in said if not arg.startswith("-")]
                # `git restore --staged .` changes only the index, so the folders that hold protected files are fine
                staged = any(a == "-S" or abbreviates(a, ("--staged",), 4) for a in said)
                worktree = any(a == "-W" or abbreviates(a, ("--worktree",), 3) for a in said)
                index_only = call.sub == "restore" and staged and not worktree
                if found := judged(paths, moved, LOST_FOLDER if moved is None else PROTECTED_WRITE, not index_only):
                    return found
    k = 0
    for group in pipelines(parsed):
        text = "\n".join(head + "\n" + body for head, body, _ in group)
        for j, (head, body, _) in enumerate(group):
            where, k = places[k], k + 1
            inner = inner_shell_code(head, body)
            if inner and depth < NESTING:
                for code in inner:
                    if found := protected_write(code, depth + 1, where, known):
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
EVERY_BRANCH = (
    "Push one task branch by name: --all, --branches, --mirror, a pattern such as refs/heads/* and a bare `:` push "
    "main too."
)
DELETES = "Don't delete a branch on the remote; ask the person if it's really needed."
THROWS_AWAY = "That command throws work away. Ask the person to run it if it's really needed."
DISCARDS_ALL = "Don't discard every change at once; ask the person."
APPLIES = "Make changes with Edit or Write, so each one is checked: git apply writes files past the guards."
# Pathspecs that stand for every file
EVERY_FILE = frozenset((".", "./", ":/", ":/*", "*", ":(top)", ":(top)*"))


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
        # git takes any prefix that names one option, so --m is --mirror and --b is --branches
        if arg.startswith("--force") or abbreviates(arg, ("--force",), 3):
            return FORCE_PUSH
        if abbreviates(arg, ("--all", "--branches", "--mirror"), 3):
            return EVERY_BRANCH
        if abbreviates(arg, ("--delete", "--prune"), 3):
            return DELETES
        letters = short_flags(arg, "o")
        if "f" in letters:
            return FORCE_PUSH
        if "d" in letters:
            return DELETES
    for spec in positionals(args, ("--push-option", "--repo", "--receive-pack", "--exec"), "o"):
        if spec.startswith("+"):
            return FORCE_PUSH
        if "*" in spec:
            return EVERY_BRANCH
        source, colon, target = spec.partition(":")
        if colon and not source:
            return DELETES if target else EVERY_BRANCH
        if re.fullmatch(r"(refs/)?(heads/)?(main|master)", target if colon else source):
            return TO_MAIN  # also heads/main, which git takes for refs/heads/main
    return None


def discard_problem(call: GitCall, args: list[str] | None = None) -> str | None:
    """reset --hard, clean without a dry run, stash drop or clear, a forced checkout or switch, and a checkout or a
    restore of the working tree's every file, read from git's own words, or from the words given with the values the
    command gives its variables put in."""
    args = argv(call.args) if args is None else args
    # The short options that take a value, whose letters are no options: clean's -enotes and `-e -n` exclude a name
    values = {"clean": "e", "checkout": "bB", "switch": "cC", "restore": "s"}.get(call.sub, "")
    groups, skip = [], False
    for arg in args:
        if skip:
            skip = False
            continue
        if arg.startswith("--"):
            skip = call.sub == "clean" and "=" not in arg and abbreviates(arg, ("--exclude",), 4)
        elif arg.startswith("-"):
            group = short_flags(arg, values)
            groups.append(group)
            skip = bool(group) and group[-1] in values and group == arg[1:]  # its value is the next word
    letters = "".join(groups)
    if call.sub == "reset" and any(abbreviates(a, ("--hard",), 3) for a in args):
        return THROWS_AWAY
    if call.sub == "clean" and not ("n" in letters or any(abbreviates(a, ("--dry-run",), 4) for a in args)):
        return THROWS_AWAY
    if call.sub == "stash" and positionals(args)[:1] in (["drop"], ["clear"]):
        return THROWS_AWAY
    if call.sub in ("checkout", "switch") and (
        "f" in letters or any(abbreviates(a, ("--force", "--discard-changes"), 3) for a in args)
    ):
        return THROWS_AWAY
    if call.sub in ("checkout", "restore"):
        staged_only = call.sub == "restore" and (
            ("S" in letters or any(abbreviates(a, ("--staged",), 4) for a in args))
            and not ("W" in letters or any(abbreviates(a, ("--worktree",), 3) for a in args))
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
    known = variables(command)
    for group in pipelines(split_shell(command)[0]):
        text = "\n".join(head + "\n" + body for head, body, _ in group)
        for k, (head, body, _) in enumerate(group):
            for code in (*inner_shell_code(head, body), *substitution_codes(head)):
                if depth < 3 and (problem := git_problem(code, depth + 1)):
                    return problem
            if runs_code(head, body, k > 0) and COMMIT_IN_CODE.search(text):
                return COMMIT_PLAINLY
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
                    if problem := push_problem(spelled(argv(call.args), known)):
                        return problem
                elif problem := discard_problem(call, spelled(argv(call.args), known)):
                    return problem
                elif call.sub == "commit":
                    if depth or not call.plain or not alone(command):
                        return COMMIT_PLAINLY
                    said = commit_form(command)  # the one form the commit gate reads the same way (ADR 0028)
                    if said is None or said[:2] != ["git", "commit"]:
                        return COMMIT_FORM
                    if not commit_as_written(command):
                        return COMMIT_AS_WRITTEN  # the gate's hook fires on the text `git commit`
                    if problems := commit_flag_problems(said[2:]):
                        return problems[0]
            # `$GIT commit -n` was no commit to the gate (the fourth and fifth rounds); other hidden commits are
            # minors, as no reading of free shell finds them all (the person chose this after the seventh, ADR 0028)
            if hidden_git_commit(head):
                return PROGRAM_BY_NAME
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


# A read-only agent's command in a form the guard reads for certain, so the words it judges are the words each program
# gets: one line of plain words, text in single quotes, or in double quotes without $, backquotes or backslashes,
# joined by |, &&, || or ;, with no redirection but 2>&1 or one to /dev/null, and no pattern. Three rounds of the
# phase 0 gate found shell syntax that the guard's scanner misread (comments, $'...', braces, variables, heredocs), and
# the fourth a pattern that gave uniq an output file the guard never saw, so ADR 0028 has these agents refuse both.
PLAIN_WORD = r"""(?:[A-Za-z0-9_./:=@%+,^~-]|'[^'\n]*'|"[^"$`\\\n]*")+"""
PLAIN_REDIRECT = r"(?:2>&1|[12]?>[ \t]*/dev/null)"
PLAIN_COMMAND = rf"[ \t]*(?:{PLAIN_WORD}|{PLAIN_REDIRECT})(?:[ \t]+(?:{PLAIN_WORD}|{PLAIN_REDIRECT}))*[ \t]*"
PLAIN = re.compile(rf"{PLAIN_COMMAND}(?:(?:\|\||&&|\||;){PLAIN_COMMAND})*")
PLAIN_TOKEN = re.compile(rf"(?P<redirect>{PLAIN_REDIRECT})|(?P<word>{PLAIN_WORD})|(?P<separator>\|\||&&|\||;)")
QUOTED_TEXT = re.compile(r"'[^']*'|\"[^\"]*\"")
PLAIN_ONLY = (
    "{agent} runs only commands the guard reads for certain (ADR 0028): one line of words, text in quotes without "
    "$, backquotes or backslashes, joined by |, &&, || or ;, no redirection but 2>&1 or one to /dev/null, no "
    "unquoted *, ? or [, and no ~ that the shell would turn into a folder. Read files with Read, and search with "
    "Grep or Glob."
)


def plain(command: str) -> bool:
    """Whether a read-only agent's command is in the plain form: PLAIN, and no `~` at a word's start or after `=` or
    `:`, where the shell puts in a home folder."""
    if not PLAIN.fullmatch(command):
        return False
    return re.search(r"(?:^|[ \t;|&=:])~", QUOTED_TEXT.sub("q", command)) is None


def plain_commands(command: str) -> list[list[str]]:
    """The words of each command of a plain command, as the program gets them: the quotes taken out, the redirections
    to /dev/null left out. With no expansion in the plain form, these are exactly the shell's words."""
    found: list[list[str]] = [[]]
    for token in PLAIN_TOKEN.finditer(command):
        if token.group("separator"):
            found.append([])
        elif word := token.group("word"):
            found[-1].append(QUOTED_TEXT.sub(lambda quoted: quoted.group(0)[1:-1], word))
    return [said for said in found if said]


def on_the_list(said: list[str], allowed: list[str]) -> bool:
    """Whether a read-only agent's command, as its words, is on its list in policy.toml: a pattern is matched against
    the words joined by single spaces, and the words it matches, such as the program and git's subcommand, must hold
    no space, and the program's no `=`. So an assignment such as `ls=1 rm`, a name such as `git diff'tool'`, which is
    git difftool, or a quoted `'git log'` matches nothing (the fourth round of the phase 0 gate), while a later word
    such as `--format='%h %s'` may hold a space."""
    if not said or "=" in said[0] or "" in said:
        return False  # an empty word anywhere, as in `just verify ''` (the seventh round), which no entry names
    line = " ".join(said)
    starts = list(itertools.accumulate((len(word) + 1 for word in said[:-1]), initial=0))
    for rx in allowed:
        if found := re.search(rx, line):
            reached = [word for word, at in zip(said, starts, strict=True) if at < max(found.end(), 1)]
            # no blank in them: an empty word is refused above, as `gh run '' view` runs as `gh run view`, and
            # `python3 ''` runs the folder's __main__.py instead of checks.py (the sixth round)
            if not any(re.search(r"\s", word) for word in reached):
                return True
    return False


def writes_from_words(commands: list[list[str]]) -> str | None:
    """What in a read-only agent's commands writes a file, runs another program or prints the environment, read from
    the words each program gets (plain_commands), so quotes or a shortened option hide nothing: the options that write
    or print it, such as gh's --jq and --template, and pytest doing more than collecting. The second round of the
    phase 0 gate got `1>`, `&>`, a quoted --output or -delete and `sort --outp=` past a pattern; the plain form of ADR
    0028 now leaves no redirection or substitution to find."""
    for said in commands:
        name, args = said[0].rsplit("/", 1)[-1], said[1:]
        if name == "uv":
            if args[:2] != ["run", "pytest"]:
                return "uv doing more than `uv run pytest`"
            if problem := pytest_problem(args[2:]):
                return problem
            continue
        for arg in args:
            if problem := writing_option(name, args, arg):
                return problem
        counted = ("--skip-fields", "--skip-chars", "--check-chars")
        if name == "uniq" and len(positionals(args, counted, "fsw")) > 1:  # -f, -s and -w take a number
            return "uniq with an output file"
    return None


# gh's short options that take a value, for each subcommand the verifier runs: in `gh run list`, -a is --all and -w
# the workflow; in `gh run view`, -a is the attempt and -w the browser. Elsewhere none is known to: the strictest way
GH_VALUES = {"list": "bceLqRstuw", "view": "ajqRt"}


def gh_letters(args: list[str], arg: str) -> str:
    """gh's short options in a word, read from its start as gh reads them: each letter is an option until one takes
    a value, which takes the rest of the word, `=` and all. So the `t` of the branch in `gh run list -btask/P0-13` is
    no template (the seventh round), while `-q=env`, `-qenv.GH_TOKEN` and, in `gh run list`, `-aq env` are jq
    filters, which the eighth round found let through."""
    if not re.match(r"-[^-]", arg):
        return ""
    values = GH_VALUES.get(next((a for a in args[:2] if a in GH_VALUES), ""), "")
    letters = ""
    for c in arg[1:]:
        if not c.isalnum():
            break
        letters += c
        if c in values:
            break
    return letters


def writing_option(name: str, args: list[str], arg: str) -> str | None:
    """An option of an allowed command that writes a file, runs another program or prints the environment, as gh's
    --jq and --template can, also shortened as getopt and git allow, inside a group of short options such as `-ao`,
    or with its value joined, as `-o/tmp/out`."""
    group = re.match(r"-([a-zA-Z0-9]*)", arg)
    letters = group.group(1) if group and not arg.startswith("--") else ""
    found = None
    if name == "git" and (arg.startswith("--output") or abbreviates(arg, ("--output",), 4)):
        found = arg  # git diff, log and show
    elif name == "git" and "grep" in args and ("O" in letters or abbreviates(arg, ("--open-files-in-pager",), 4)):
        found = arg  # opens the files in a pager program, which may be any command
    elif (
        (name == "sort" and ("o" in letters or abbreviates(arg, ("--output", "--compress-program"), 3)))
        or (name == "tree" and ("o" in letters or "R" in letters or abbreviates(arg, ("--output",), 3)))
        or (name == "file" and ("C" in letters or abbreviates(arg, ("--compile",), 4)))
    ):
        found = arg  # tree's -R writes 00Tree.html into each folder
    elif name == "rg" and arg.partition("=")[0] in ("--pre", "--hostname-bin"):
        found = arg  # runs a program
    elif name == "gh" and "view" in args[:2] and (arg.partition("=")[0] == "--web" or "w" in gh_letters(args, arg)):
        found = arg  # opens a browser (the fourth round); in `gh run list`, -w is --workflow (the fifth)
    elif name == "gh" and (arg.partition("=")[0] in ("--jq", "--template") or {"q", "t"} & set(gh_letters(args, arg))):
        found = arg  # jq's `env` and a template can print the environment, tokens included (the sixth round)
    return f"`{found}`, which writes a file, runs another program or prints the environment" if found else None


COLLECTS = frozenset(("--collect-only", "--co", "--collectonly"))
# What a read-only agent's pytest may take besides paths and node ids: options that choose or show what is collected
PYTEST_FLAGS = COLLECTS | frozenset(
    (
        "--quiet",
        "--verbose",
        "--no-header",
        "--no-summary",
        "--strict-markers",
        "--strict-config",
        "--exitfirst",
        "--continue-on-collection-errors",
        "--disable-warnings",
        "--noconftest",
        "--pyargs",
        "--doctest-modules",
        "--fixtures",
        "--fixtures-per-test",
        "--markers",
        "--showlocals",
    )
)
PYTEST_VALUES = frozenset(
    (
        "--tb",
        "--ignore",
        "--ignore-glob",
        "--deselect",
        "--rootdir",
        "--import-mode",
        "--color",
        "--maxfail",
        "--confcutdir",
        "--doctest-glob",
        "--verbosity",
    )
)


def pytest_problem(args: list[str]) -> str | None:
    """Why a read-only agent's `uv run pytest` may do more than collect: --collect-only must stand as a word of its
    own, and every other option must only choose or show what is collected. --junitxml, -o, --basetemp, --debug, -p
    and @file, among others, write files or load code, and `--deselect=--collect-only` runs the tests. pytest reads
    any word that starts with `@` as a file of more options and loads the plugin of any word that starts with `-p`,
    wherever they stand, even as another option's value or after `--` (the fourth round of the phase 0 gate)."""
    for arg in args:
        if arg.startswith("@"):
            return f"`{arg}`, which reads more options from a file"
        if "$" in arg:
            # pytest expands a variable in --rootdir and prints it, so `'--rootdir=$GH_TOKEN'` printed the token (the
            # eighth round); the plain form lets `$` through only in quotes, where the shell leaves it to pytest
            return f"`{arg}`, whose `$` pytest can expand and print"
    for k, arg in enumerate(args):
        plugin = args[k + 1] if arg == "-p" and k + 1 < len(args) else arg[2:] if arg.startswith("-p") else None
        if plugin is not None and not plugin.strip().removeprefix("=").startswith("no:"):
            return f"`{arg}`, which loads a plugin"
    if "--" in args and any(arg.startswith("-") for arg in args[args.index("--") + 1 :]):
        return "an option after `--`, which pytest still reads"
    collects, i = False, 0
    while i < len(args):
        arg = args[i]
        i += 1
        if arg == "--":
            break  # paths from here on
        if not arg.startswith("-") or arg == "-":
            continue  # a path or node id
        name, equals, _value = arg.partition("=")
        if name in PYTEST_FLAGS and not equals:
            collects = collects or name in COLLECTS
        elif name in PYTEST_VALUES:
            i += 0 if equals else 1
        elif re.fullmatch(r"-[qvxls]+", arg):
            continue
        elif short := re.fullmatch(r"-([kmrWp])(.*)", arg, re.S):
            letter, value = short.groups()
            if not value:
                value = args[i] if i < len(args) else ""
                i += 1
            if letter == "p" and not value.removeprefix("=").startswith("no:"):
                return f"`-p {value}`, which loads a plugin"
        else:
            return f"`{arg}`, which collecting doesn't need"
    return None if collects else "pytest without --collect-only as a word of its own, which runs the tests"


def in_quotes(spans: list[tuple[int, int]], pos: int) -> bool:
    return any(start < pos <= end for start, end in spans)


def check(event: dict[str, Any]) -> tuple[str, str] | None:
    raw = (event.get("tool_input") or {}).get("command", "")
    command = join_continuations(raw)
    agent = event.get("agent_type") or ""
    rules = policy()["bash"]
    readonly = agent in policy()["agents"]["readonly"]
    if found := secret_file(command, readonly=readonly):
        path, process = found
        if process and readonly:
            return "deny", (
                f"{agent} reads nothing under /proc or /dev/fd, which hold each process's environment, and `{path}` "
                "leads there. Read the project's files with Read, Grep or Glob."
            )
        if process:
            return "deny", (
                f"`{path}` is a process's own file under /proc, where its environment is, and no command may read "
                "it. The rest of /proc, such as /proc/cpuinfo, can be read."
            )
        return "deny", (
            f"`{path}` holds credentials, and no command may read it. If the task needs a value from "
            "it, ask the person; for the variable names, read .env.example."
        )
    if unreadable_heredoc(command):
        return "deny", UNCLOSED_HEREDOC
    if readonly:
        if not plain(raw):
            return "deny", PLAIN_ONLY.format(agent=agent)
        allowed = rules["verifier_allow"] if agent == "verifier" else rules["readonly_allow"]
        commands = plain_commands(raw)
        recipe = any(said[0] == "just" for said in commands)
        redirected = any(token.group("redirect") for token in PLAIN_TOKEN.finditer(raw))
        if (
            agent == "verifier"
            and recipe
            and (redirected or len(commands) > 1 or not on_the_list(commands[0], allowed))
        ):
            return "deny", RECIPE_ALONE
        for said in commands:
            if "" in said:
                return "deny", (
                    f"{agent} only reads and runs its checks, and `{shlex.join(said)[:80]}` holds an empty word, "
                    "which bash passes on as a word of its own, so the program gets more than its list names."
                )
            if not on_the_list(said, allowed) or re.search(rules["readonly_forbid"], raw):
                return "deny", (
                    f"{agent} only reads and runs its checks; `{' '.join(said)[:80]}` is not on its list "
                    "in policy.toml [bash]. Report what you need instead of doing it."
                )
        if what := writes_from_words(commands):
            return "deny", (
                f"{agent} only reads and runs its checks, and this command holds {what}. Report what you need "
                "instead, or search for a fragment without it."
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
