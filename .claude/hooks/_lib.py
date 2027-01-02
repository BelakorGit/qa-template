"""Shared helpers for the builder-kit hooks (blueprint section 23, Phase 0.0).

Standard library only, so every hook runs with plain python3 before any `uv sync`.
"""

from __future__ import annotations

import ast
import copy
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
from typing import Any, NamedTuple, NoReturn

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

# A heredoc whose delimiter is a plain name, alone or in quotes, such as EOF, 'EOF' or "EOF". Any other `<<`, such as
# `<<\EOF` or `<<E"OF"`, whose delimiter bash reads otherwise, counts as a heredoc that never closes (unclosed_heredoc).
HEREDOC = re.compile(r"<<(-?)[ \t]*(['\"]?)([A-Za-z_][\w.-]*)\2(?=[\s;&|<>()]|$)")

Segment = tuple[str, str, str]
Heredoc = tuple[str, bool, bool]  # its delimiter, whether `<<-` strips leading tabs, whether the delimiter is quoted


def heredoc_at(text: str, i: int) -> tuple[Heredoc, int] | None:
    """The heredoc whose `<<` is at i, and where its operator ends."""
    match = HEREDOC.match(text, i)
    if match is None:
        return None
    return (match.group(3), match.group(1) == "-", bool(match.group(2))), match.end()


def backquote_end(text: str, j: int) -> int:
    """Just after the backquote that closes a backquoted command whose code starts at j: the next one no backslash
    escapes, as bash finds it, whatever quotes or comments the code holds."""
    return min(_backquote_close(text, j) + 1, len(text))


def _backquote_close(text: str, j: int) -> int:
    """Where the backquote that closes a backquoted command whose code starts at j stands, or the text's length."""
    n = len(text)
    while j < n and text[j] != "`":
        j += 2 if text[j] == "\\" else 1
    return min(j, n)


def _inline_heredocs(command: str, i: int, pending: list[Heredoc], head: list[str]) -> tuple[int, bool]:
    """Inside `$(...)`: keep the bodies of the heredocs that start at i in the head, delimiter lines included, and
    return where they end and whether every delimiter line came."""
    end, closed = _bodies_end(command, i, pending, nested=True)
    head.append(command[i:end])
    pending.clear()
    return end, closed


def _arithmetic_end(text: str, i: int) -> int:
    """Just after the `))` that closes the arithmetic whose `((` starts at i, as in `$((1 << 2))` or `(( x++ ))`,
    where `<<` is a shift and no heredoc. A parenthesis in quotes or in a `$(...)` in it doesn't count: the sixth
    round of the phase 0 gate found that the `(` of `"$((1 + $(grep -c '(' f)))"` held it open past its end."""
    depth, j, n = 0, i, len(text)
    while j < n:
        c = text[j]
        if c == "\\":
            j += 2
            continue
        if c in "'\"":
            close = text.find(c, j + 1)
            j = n if close < 0 else close + 1
            continue
        if text.startswith("$(", j) and not text.startswith("$((", j):
            j = substitution_end(text, j + 2) + 1
            continue
        if c == "`":
            j = backquote_end(text, j + 1)
            continue
        depth += {"(": 1, ")": -1}.get(c, 0)
        j += 1
        if depth == 0:
            return j
    return n


def split_shell(command: str) -> tuple[list[Segment], list[tuple[int, int]]]:
    """Split at `&&`, `||`, `;`, `|`, `|&`, `&` and newlines outside quotes, heredoc bodies, `$(...)` and backquotes.

    Returns each command as (head, body, separator): the head is its text with any quoted strings,
    even ones that span lines; the body is the text of its heredocs; the separator is what ended it.
    Also returns the spans of quoted text. A `$(...)` or backquoted command stays whole in the head of the command
    around it, heredocs included, as `substitutions` reads it from there: the second round of the phase 0 gate found
    that `x=$(cd docs; rm -rf blueprint)` was split at its `;`, so the cd was lost. A comment is left out, and `<<`
    in arithmetic is a shift: the third round found that `ls # <<x` or `echo $((1<<x))` made every later line a
    heredoc's text, and an apostrophe in a comment opened a quote.
    """
    found, spans, _closed = _split(command)
    return found, spans


def unclosed_heredoc(command: str) -> bool:
    """Whether a heredoc of the command never gets its delimiter line, so the guard can't tell where its text ends and
    the commands after it begin."""
    return not _split(command)[2]


# One pass of a character scanner; splitting it up would scatter the quote and heredoc state.
def _split(command: str) -> tuple[list[Segment], list[tuple[int, int]], bool]:  # noqa: PLR0912, PLR0915
    found: list[Segment] = []
    spans: list[tuple[int, int]] = []
    head: list[str] = []
    body: list[str] = []
    pending: list[Heredoc] = []
    issues: list[str] = []  # what double_quote_end found it can't read, such as a heredoc that ends early
    quote, start, i, n = "", 0, 0, len(command)
    nested = 0  # open `$(` and the `(` inside one
    closed = True  # every heredoc so far got its delimiter line, and got it alone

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
            if c == quote:
                spans.append((start, i))
                quote = ""
            i += 1
            continue
        if c == "'":
            quote, start = c, i
            head.append(c)
            i += 1
            continue
        if c == '"':  # read whole: a quote inside a $(...) in it doesn't end it, as in "$(grep -c "x #5" f)"
            end = double_quote_end(command, i + 1, issues)
            head.append(command[i:end])
            spans.append((i, end - 1 if command[end - 1 : end] == '"' and end - 1 > i else n))
            i = end
            continue
        if c == "`":  # read whole, to the backquote bash ends it at; a heredoc in it ends there too
            end = backquote_end(command, i + 1)
            head.append(command[i:end])
            i = end
            continue
        if c == "\\" and i + 1 < n:
            head.append(command[i : i + 2])
            i += 2
            continue
        if c == "#" and comment_starts(command, i):
            end = command.find("\n", i)  # a comment: left out, while its newline still ends the command
            end = n if end == -1 else end
            if nested:
                head.append(command[i:end])  # kept for substitution_end, which skips it too: its `)` or `'` is no code
            i = end
            continue
        if command.startswith("${", i):  # read whole: no comment or heredoc in it, as in ${x/ #/_}
            end = _param_end(command, i)
            head.append(command[i:end])
            i = end
            continue
        if command.startswith("$((", i):  # `<<` in arithmetic is a shift, not a heredoc
            end = _arithmetic_end(command, i + 1)
            head.append(command[i:end])
            i = end
            continue
        if not nested and command.startswith("((", i) and (end := arithmetic_command_end(command, i, "".join(head))):
            head.append(command[i:end])  # `(( x << 2 ))`, though `((ls); cd docs)` is two subshells
            i = end
            continue
        if command.startswith(("$(", "<(", ">("), i):  # a process substitution keeps its heredocs too (the sixth round)
            nested += 1
            head.append(command[i : i + 2])
            i += 2
            continue
        if nested and c in "()":
            nested += 1 if c == "(" else -1
        if command.startswith("<<<", i):
            head.append("<<<")
            i += 3
            continue
        if heredoc := heredoc_at(command, i):
            pending.append(heredoc[0])
            head.append(command[i : heredoc[1]])
            i = heredoc[1]
            continue
        if command.startswith("<<", i):  # a delimiter the guard doesn't read, such as \EOF or E"OF"
            closed = False
            head.append("<<")
            i += 2
            continue
        if nested:  # its separators, newlines and heredocs belong to the command around it
            head.append(c)
            i += 1
            if c == "\n":
                i, inline_closed = _inline_heredocs(command, i, pending, head)
                closed = closed and inline_closed
            continue
        if c == "\n":
            i += 1
            codes: list[str] = []
            for heredoc in pending:
                lines, i, ended = _read_body(command, i, heredoc, nested=False)
                body.extend(line + "\n" for line in lines)
                codes += [] if heredoc[2] else body_code("\n".join(lines))
                closed = closed and ended
            pending.clear()
            flush("\n")
            if codes:  # bash runs the $(...) and backquotes in an unquoted heredoc's text: judged as a command of
                # their own, as `: $(...)`, so they aren't words of the command that reads the heredoc (the fifth round)
                found.append((": " + " ".join(f"$({code})" for code in codes), "", "\n"))
            continue
        if command[i : i + 2] in ("&&", "||", "|&"):
            flush(command[i : i + 2])
            i += 2
            continue
        pipe = c == "|" and command[i - 1 : i] != ">"  # `>|` is a redirection that overwrites, not a pipe
        if c == ";" or pipe or (c == "&" and command[i - 1 : i] not in (">", "<") and command[i + 1 : i + 2] != ">"):
            flush(c)
            i += 1
            continue
        head.append(c)
        i += 1
    if quote:
        spans.append((start, n))
    flush()
    return found, spans, closed and not pending and not issues


def comment_starts(text: str, i: int, start: int = 0) -> bool:
    """Whether the `#` at i begins a comment, as bash reads it: where no word has begun, at the start, after an
    unescaped space, tab or newline, or after `;`, `&`, `|` or `(`. After a quote, a `)` or a `}` the word goes on, as
    in `$(date)#1`, and an escaped space belongs to the word, as in `a\\ #b`. The fourth round of the phase 0 gate found
    each of these read as a comment, which hid the rest of the line from every check."""
    if i == start:
        return True
    if text[i - 1] not in " \t\n;&|(":
        return False
    before = text[: i - 1]
    return (len(before) - len(before.rstrip("\\"))) % 2 == 0


def _param_end(text: str, i: int, in_double: bool = False) -> int:
    """Just after the `}` that closes the `${...}` at i. Quotes, substitutions and a nested `${...}` in it are skipped;
    in double quotes a single quote in it is a plain character. A bare `{` opens nothing, as in `${line%%{*}`, which
    bash closes at its first `}`: the fifth round of the phase 0 gate found that counting it hid a later cd."""
    j, n = i + 2, len(text)
    while j < n:
        c = text[j]
        if c == "\\":
            j += 2
        elif c == "'" and not in_double:
            close = text.find("'", j + 1)
            j = n if close < 0 else close + 1
        elif c == '"':
            j = double_quote_end(text, j + 1)
        elif text.startswith(("$(", "<(", ">("), j):
            j = substitution_end(text, j + 2) + 1
        elif text.startswith("${", j):
            j = _param_end(text, j, in_double)
        elif c == "}":
            return j + 1
        else:
            j += 1
    return n


def words(text: str) -> list[str]:
    try:
        return shlex.split(text, posix=True)
    except ValueError:
        return text.split()


ARITHMETIC_AFTER = frozenset(
    ("", "if", "then", "else", "elif", "do", "while", "until", "!", "time", "{", "(", "&&", "||", "for")
)


def arithmetic_command_end(command: str, i: int, before: str) -> int | None:
    """Just after the `))` of an arithmetic command `(( ... ))` at i, where a command may begin, or None: bash takes
    `((` for arithmetic only if the `(` after the first one closes right before a `)`, and else for two subshells, as
    in `((ls); cd docs; ls)`, which the fourth round of the phase 0 gate found read as arithmetic."""
    said = before.split()
    last = said[-1] if said else ""
    if last not in ARITHMETIC_AFTER:
        return None
    depth, j, n = 1, i + 2, len(command)
    while j < n:
        c = command[j]
        if c == "\\":
            j += 2
            continue
        if c in "'\"":
            close = command.find(c, j + 1)
            j = n if close < 0 else close + 1
            continue
        depth += {"(": 1, ")": -1}.get(c, 0)
        j += 1
        if depth == 0:
            return j + 1 if command.startswith(")", j) else None
    return None


def _heredoc_end(command: str, i: int, pending: list[Heredoc]) -> int:
    """Where the heredoc bodies that start at i, outside any $(...), end: just after the last one's delimiter line."""
    return _bodies_end(command, i, pending, nested=False)[0]


def _bodies_end(command: str, i: int, pending: list[Heredoc], nested: bool) -> tuple[int, bool]:
    """Where the heredoc bodies that start at i end, and whether each one got its delimiter line alone (_read_body)."""
    closed = True
    for heredoc in pending:
        _lines, i, ended = _read_body(command, i, heredoc, nested)
        closed = closed and ended
    return i, closed


def _read_body(command: str, i: int, heredoc: Heredoc, nested: bool) -> tuple[list[str], int, bool]:
    """The lines of the heredoc body that starts at i, as bash reads them, where it ends, and whether it got its
    delimiter line alone. In an unquoted heredoc a line that ends in an odd number of backslashes goes on to the next,
    so `EO\\` and `F` make the delimiter EOF, and `<<-` strips the tabs before the joined line. Inside `$(...)` bash
    5.2 also ends a heredoc at a line that starts with its delimiter and holds a `)` after it, such as `EOF)` or
    `PYTHON = str(1)` under `PY`, and reads the rest of the line as commands; inside one (nested), such a line counts
    as no delimiter line, so the command is refused rather than read two ways. Outside, bash reads it as text, as the
    fifth round of the phase 0 gate found. A backquoted command ends at its backquote, heredoc or not."""
    delimiter, strip_tabs, quoted = heredoc
    lines: list[str] = []
    n = len(command)
    while i < n:
        line, i = _body_line(command, i, quoted)
        if strip_tabs:
            line = line.lstrip("\t")
        if line == delimiter:
            return lines, i, True
        if nested and early_delimiter(line, delimiter):
            return lines, i, False
        lines.append(line)
    return lines, i, False


def _body_line(command: str, i: int, quoted: bool) -> tuple[str, int]:
    """The heredoc body line at i and where the next one starts (see _read_body)."""
    parts, n = [], len(command)
    while True:
        j = command.find("\n", i)
        line, i = command[i : n if j == -1 else j], n if j == -1 else j + 1
        trailing = len(line) - len(line.rstrip("\\"))
        if quoted or trailing % 2 == 0 or j == -1:
            parts.append(line)
            return "".join(parts), i
        parts.append(line[:-1])


def early_delimiter(line: str, delimiter: str) -> bool:
    """Whether bash may end a heredoc at this body line though it isn't the delimiter alone (see _read_body)."""
    return line.startswith(delimiter) and ")" in line[len(delimiter) :]


def body_code(text: str) -> list[str]:
    """The code of each `$(...)` and backquoted command in an unquoted heredoc's text, which bash runs: the text reads
    like double-quoted text, where a quote is a plain character, so only a backslash keeps a `$` or backquote from
    starting one. A `$((` counts too, as it may hold one."""
    found, j, n = [], 0, len(text)
    while j < n:
        if text[j] == "\\":
            j += 2
        elif text.startswith("$(", j):
            end = substitution_end(text, j + 2)
            found.append(text[j + 2 : end])
            j = end + 1
        elif text[j] == "`":
            close = _backquote_close(text, j + 1)
            found.append(text[j + 1 : close])
            j = close + 1
        else:
            j += 1
    return found


def _joined_double_quoted(text: str) -> str:
    """Double-quoted text as the shell reads it: a backslash before a newline is taken out, and a $(...) in it is
    joined as code, where a heredoc's text stays as it is. The fifth round of the phase 0 gate found that taking the
    backslash out there too hid a heredoc's delimiter line, as in `a="$(cat <<'EOF'⏎see \\⏎EOF⏎)"`, and with it every
    line up to the next heredoc."""
    out, i, n = [], 0, len(text)
    while i < n:
        if text[i] == "\\" and i + 1 < n:
            out.append("" if text[i + 1] == "\n" else text[i : i + 2])
            i += 2
        elif text.startswith("$((", i):
            end = _arithmetic_end(text, i + 1)
            out.append(text[i:end])
            i = end
        elif text.startswith("$(", i):
            end = substitution_end(text, i + 2)
            out.append("$(" + join_continuations(text[i + 2 : end]) + text[end : end + 1])
            i = end + 1
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


def _current(out: list[str]) -> str:
    """The text of the command being read, since the last separator."""
    return re.split(r"[\n;&|]", "".join(out))[-1]


# A character scanner, like split_shell's: splitting it up would scatter the quote and heredoc state.
def join_continuations(command: str) -> str:  # noqa: PLR0912, PLR0915
    """The command as the shell reads it: a backslash that ends a line joins the next line to it.

    Not in single quotes, comments or heredoc bodies, where a backslash before a newline stays. The guards judge this
    form, so a command that is split over lines is judged whole.
    """
    out: list[str] = []
    pending: list[Heredoc] = []
    quote, i, n = "", 0, len(command)
    while i < n:
        c = command[i]
        if quote == "'":
            quote = "" if c == "'" else quote
            out.append(c)
            i += 1
        elif c == "\\" and i + 1 < n:
            if command[i + 1] != "\n":
                out.append(command[i : i + 2])
            i += 2
        elif c == "'":
            quote = c
            out.append(c)
            i += 1
        elif c == '"':  # read whole, as split_shell does; a backslash before a newline in it joins the lines too
            j = double_quote_end(command, i + 1)
            out.append(_joined_double_quoted(command[i:j]))
            i = j
        elif c == "#" and comment_starts(command, i):
            j = command.find("\n", i)
            j = n if j == -1 else j
            out.append(command[i:j])
            i = j
        elif command.startswith("${", i):
            j = _param_end(command, i)
            out.append(command[i:j])
            i = j
        elif command.startswith("$((", i):
            j = _arithmetic_end(command, i + 1)  # `<<` in arithmetic is a shift
            out.append(command[i:j])
            i = j
        elif command.startswith("((", i) and (j := arithmetic_command_end(command, i, _current(out)) or 0):
            out.append(command[i:j])  # `(( a << b ))`: no heredoc, so the next lines are joined too (the fifth round)
            i = j
        elif command.startswith("<<<", i):
            out.append("<<<")
            i += 3
        elif heredoc := heredoc_at(command, i):
            pending.append(heredoc[0])
            out.append(command[i : heredoc[1]])
            i = heredoc[1]
        elif c == "\n" and pending:
            j = _heredoc_end(command, i + 1, pending)
            out.append(command[i:j])
            pending.clear()
            i = j
        else:
            out.append(c)
            i += 1
    return "".join(out)


class Word(NamedTuple):
    """One word of a command as the program receives it, or an operator that the shell keeps for itself."""

    text: str
    op: bool = False  # a redirection, or one of ( ) $( and the backquote
    line: int = 0  # how many line continuations come before it in the command
    glued: bool = False  # it follows the word or operator before it with no space, as `$(` and `/x` in `a=$(b)/x`


REDIRECT = re.compile(r"&>>|&>|>>|>\||>&|<<<|<<-|<<|<>|<&|>|<")
# The redirections that write a file; `>&` does too, unless a file descriptor follows it
OUTPUT_REDIRECT = re.compile(r"\d*(?:>>|>\||>&|<>|>)|&>>|&>")


# One pass of a character scanner, like split_shell.
def shell_words(text: str) -> list[Word]:  # noqa: PLR0912, PLR0915
    """Split one command into words as the shell does: quotes removed, escapes resolved, a comment dropped.

    A line continuation joins two lines without splitting a word; each word's `line` counts the continuations before
    it. Redirections (`>`, `2>&1`, `&>`, `>|`, `<<`) and `(`, `)`, `$(` and the backquote come as operators of
    their own, and the word after a redirection is its target. `$(...)` in double quotes stays part of the word:
    `substitutions` finds it.
    """
    found: list[Word] = []
    buf: list[str] = []
    begun: int | None = None  # the line the current word began on
    line, i, n = 0, 0, len(text)
    gap, glued = True, False  # a space since the last word or operator; whether the current word follows one

    def start() -> None:
        nonlocal begun, glued
        if begun is None:
            begun = line
            glued = bool(found) and not gap

    def end() -> None:
        nonlocal begun, gap
        if begun is not None:
            found.append(Word("".join(buf), line=begun, glued=glued))
            buf.clear()
            begun, gap = None, False

    while i < n:
        c = text[i]
        if c == "\\" and i + 1 < n:
            if text[i + 1] == "\n":
                line += 1
            else:
                start()
                buf.append(text[i + 1])
            i += 2
        elif c == "'":
            start()
            j = text.find("'", i + 1)
            j = n if j == -1 else j
            buf.append(text[i + 1 : j])
            i = j + 1
        elif c == '"':
            start()
            i += 1
            while i < n and text[i] != '"':
                if text[i] == "\\" and text[i + 1 : i + 2] in ('"', "\\", "$", "`", "\n"):
                    if text[i + 1] == "\n":
                        line += 1
                    else:
                        buf.append(text[i + 1])
                    i += 2
                elif text[i] == "`" or (text.startswith("$(", i) and not text.startswith("$((", i)):
                    # read whole: a quote inside doesn't end the string, as in "$(dirname "/tmp/a b")", which the
                    # seventh round found read as two words
                    close = backquote_end(text, i + 1) if text[i] == "`" else substitution_end(text, i + 2) + 1
                    buf.append(text[i:close])
                    line += text.count("\\\n", i, close)
                    i = close
                else:
                    buf.append(text[i])
                    i += 1
            i += 1
        elif c in " \t\n":
            end()
            gap = True
            if c == "\n":
                line += 1
            i += 1
        elif c == "#" and begun is None:
            j = text.find("\n", i)
            i = n if j == -1 else j
        elif c in "<>" or (c == "&" and text[i + 1 : i + 2] == ">"):
            fd = "".join(buf) if begun is not None and "".join(buf).isdigit() else ""
            if fd:
                buf.clear()
                begun = None
            else:
                end()
                glued = bool(found) and not gap
            match = REDIRECT.match(text, i)
            op = match.group(0) if match else c
            found.append(Word(fd + op, op=True, line=line, glued=glued))
            gap = False
            i += len(op)
        elif text.startswith("${", i):
            # read whole, as bash does: the space of `${GIT:-env git}` is no word break (the eighth round)
            start()
            close = _param_end(text, i)
            buf.append(text[i:close])
            line += text.count("\\\n", i, close)
            i = close
        elif c in "()`" or text.startswith("$(", i):
            end()
            op = "$(" if c == "$" else c
            found.append(Word(op, op=True, line=line, glued=bool(found) and not gap))
            gap = False
            i += len(op)
        else:
            start()
            buf.append(c)
            i += 1
    end()
    return found


def substitutions(text: str) -> list[str]:
    """The code inside each `$(...)`, `<(...)`, `>(...)` and backquoted command of the text, in double quotes too."""
    return [text[start:end] for start, end in substitution_spans(text)]


def substitution_spans(text: str) -> list[tuple[int, int]]:
    """Where the code inside each substitution of the text starts and ends, as `substitutions` finds them."""
    found: list[tuple[int, int]] = []
    quote, i, n = "", 0, len(text)
    while i < n:
        c = text[i]
        if quote == "'":
            quote = "" if c == "'" else quote
            i += 1
        elif c == "\\":
            i += 2
        elif c == "'" and not quote:
            quote = "'"
            i += 1
        elif c == '"':
            quote = "" if quote else '"'
            i += 1
        elif text.startswith(("$(", "<(", ">("), i):
            end = substitution_end(text, i + 2)
            found.append((i + 2, end))
            i = end + 1
        elif c == "`":
            close = _backquote_close(text, i + 1)
            found.append((i + 1, close))
            i = close + 1
        else:
            i += 1
    return found


# A character scanner, like split_shell's: splitting it up would scatter the quote and heredoc state.
def substitution_end(text: str, i: int, issues: list[str] | None = None) -> int:  # noqa: PLR0912
    """Where the `)` that closes a substitution whose code starts at i lies, or the text's length: a parenthesis in
    quotes, a comment or a heredoc body doesn't count. The phase 0 gate's second round found that the `1)` of a commit
    message in `$(cat <<'EOF' ...)` ended the substitution there, so the backquotes after it looked like commands.
    A heredoc in it that never gets its delimiter line alone, or a `<<` whose delimiter the guard doesn't read, goes
    into issues, if given."""
    depth, pending, n, j = 1, [], len(text), i
    while j < n:
        c = text[j]
        if c == "\\":
            j += 2
        elif c == "'":
            close = text.find("'", j + 1)
            j = n if close < 0 else close + 1
        elif c == '"':
            j = double_quote_end(text, j + 1, issues)
        elif c == "`":
            j = backquote_end(text, j + 1)
        elif c == "#" and comment_starts(text, j, i):
            close = text.find("\n", j)
            j = n if close < 0 else close
        elif text.startswith("${", j):
            j = _param_end(text, j)
        elif text.startswith("<<<", j):
            j += 3
        elif heredoc := heredoc_at(text, j):
            pending.append(heredoc[0])
            j = heredoc[1]
        elif text.startswith("<<", j):
            if issues is not None:
                issues.append("a heredoc delimiter the guard doesn't read")
            j += 2
        elif c == "\n" and pending:
            j, closed = _bodies_end(text, j + 1, pending, nested=True)
            if not closed and issues is not None:
                issues.append("a heredoc without its delimiter line alone")
            pending = []
        elif text.startswith("$((", j):
            j = _arithmetic_end(text, j + 1)  # `<<` in arithmetic is a shift
        elif text.startswith("$(", j):
            j = substitution_end(text, j + 2, issues) + 1
        else:
            depth += {"(": 1, ")": -1}.get(c, 0)
            if depth == 0:
                return j
            j += 1
    return n


def double_quote_end(text: str, j: int, issues: list[str] | None = None) -> int:
    """Just after the `"` that closes a double-quoted string whose text starts at j: an escaped quote, or one in a
    `$(...)` or backquotes inside it, doesn't close it. What a `$(...)` in it can't read goes into issues."""
    n = len(text)
    while j < n:
        c = text[j]
        if c == "\\":
            j += 2
        elif c == '"':
            return j + 1
        elif text.startswith("$((", j):
            j = _arithmetic_end(text, j + 1)  # `<<` in arithmetic is a shift, as in "$((1 << 2))"
        elif text.startswith("$(", j):
            j = substitution_end(text, j + 2, issues) + 1
        elif text.startswith("${", j):
            j = _param_end(text, j, in_double=True)
        elif c == "`":
            j = backquote_end(text, j + 1)
        else:
            j += 1
    return n


def argv(found: list[Word]) -> list[str]:
    """The arguments a program gets from these words: no redirection or its target, and nothing after a `)`."""
    out: list[str] = []
    target = False
    for word in found:
        if target:
            target = False
        elif word.op and word.text in ("(", ")", "$(", "`"):
            break
        elif word.op:
            target = True  # a redirection: the next word is its target
        else:
            out.append(word.text)
    return out


# --- git commands in a shell command ---------------------------------------------------------

# git's own options that take the next word as their value
GIT_OPTIONS_WITH_VALUE = frozenset(
    ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env", "--attr-source")
)
# Names an alias can't take over, so the guards look up no alias for them. A list literal would take one line per name.
GIT_BUILTINS = frozenset(
    """add am annotate apply archive bisect blame branch bundle cat-file check-attr check-ignore check-mailmap
    check-ref-format checkout checkout-index cherry cherry-pick citool clean clone column commit commit-graph
    commit-tree config count-objects credential describe diagnose diff diff-files diff-index diff-tree difftool
    fast-export fast-import fetch fetch-pack filter-branch fmt-merge-msg for-each-ref format-patch fsck gc grep gui
    hash-object help hook index-pack init instaweb interpret-trailers log ls-files ls-remote ls-tree mailinfo mailsplit
    maintenance merge merge-base merge-file merge-tree mergetool mktag mktree multi-pack-index mv name-rev notes
    pack-objects pack-refs prune pull push range-diff read-tree rebase reflog refs remote repack replace replay
    request-pull rerere reset restore rev-list rev-parse revert rm send-email shortlog show show-branch show-ref
    sparse-checkout stash status stripspace submodule switch symbolic-ref tag update-index update-ref var
    verify-commit verify-pack verify-tag version whatchanged worktree write-tree""".split()  # noqa: SIM905
)
# How deep the guards follow code inside code, such as a shell alias that runs another
NESTING = 3


class GitCall(NamedTuple):
    """One git command in a shell command's words."""

    sub: str  # what git runs: the subcommand, the command an alias stands for, or "!<code>" for a shell alias
    args: list[Word]  # the words after the subcommand, an alias's own words first
    plain: bool  # `git <subcommand>` as a command of its own: nothing before git, no option, all on one line
    configs: tuple[str, ...] = ()  # the `-c <name>=<value>` settings before the subcommand
    chdir: tuple[str, ...] = ()  # the folders of `-C <path>` and `--work-tree`, from which git reads its paths


def git_alias(name: str, configs: list[str]) -> str | None:
    """What the git alias `name` stands for, from a `-c alias.<name>=...` option or from git's config."""
    key = f"alias.{name}".lower()
    for config in configs:
        option, _, value = config.partition("=")
        if option.lower() == key:
            return value
    if not re.fullmatch(r"[A-Za-z][\w-]*", name):
        return None
    return git("config", "--get", f"alias.{name}").strip() or None


def _past_substitution(found: list[Word], i: int) -> int:
    """Just after the `)` or backquote that closes the substitution whose `$(` or backquote is found[i]."""
    if found[i].text == "`":
        j = next((j for j in range(i + 1, len(found)) if found[j].op and found[j].text == "`"), len(found))
        return min(j + 1, len(found))  # an unclosed one runs to the end
    depth = 0
    for j in range(i, len(found)):
        if found[j].op and found[j].text in ("$(", "("):
            depth += 1
        elif found[j].op and found[j].text == ")":
            depth -= 1
            if depth == 0:
                return j + 1
    return len(found)


def _word_end(found: list[Word], i: int) -> int:
    """Just after the shell word that starts at found[i], with the substitutions and text glued to it, as the `$(pwd)`
    and `/.git` of `--git-dir=$(pwd)/.git` are."""
    while True:
        i = _past_substitution(found, i) if found[i].op and found[i].text in ("$(", "`") else i + 1
        if i >= len(found) or not found[i].glued or (found[i].op and found[i].text not in ("$(", "`")):
            return i


# What `-C` gets for the project's folder; the guard's chdir takes it for the folder git works in from there
TOPLEVEL = "$(git rev-parse --show-toplevel)"


def _git_options(found: list[Word], i: int) -> tuple[int, list[str], list[str]]:
    """Where git's subcommand stands after its own options from found[i], and the `-c` settings and folders (`-C`,
    `--work-tree`) among them. Each option and its value is passed over whole, with a substitution in it, as in
    `git -C $(...) commit` or `-c x=$(...)`, which the sixth round of the phase 0 gate found hid the commit after it."""
    configs: list[str] = []
    chdir: list[str] = []
    while i < len(found):
        if found[i].op and found[i].text not in ("(", ")", "$(", "`") and i + 1 < len(found):
            # a redirection and its target, as in `git 2>/dev/null commit` (the seventh round)
            i = _word_end(found, i + 1)
            continue
        if found[i].op or not found[i].text.startswith("-"):
            break
        option, end = found[i].text, _word_end(found, i)
        if option.startswith("--work-tree="):
            chdir.append(option.partition("=")[2] if end == i + 1 else "$(")  # a folder the guard can't know
        elif option in ("-C", "--work-tree") and end > i + 1:
            chdir.append("$(")  # -C$(pwd)
        elif option in GIT_OPTIONS_WITH_VALUE and end == i + 1 and end < len(found):
            value, end = found[end].text, _word_end(found, end)
            whole = end == i + 2  # no substitution glued to the value, as in `-c core.hooksPath=$(...)`
            if " ".join(w.text for w in found[i + 1 : end]) == f"$( {TOPLEVEL[2:-1]} )":
                value, whole = TOPLEVEL, True  # `-C $(git rev-parse --show-toplevel)`, which names the project's folder
            if option == "-c":
                configs.append(value if whole else f"{value}$(")  # the key stays known
            elif option in ("-C", "--work-tree"):
                chdir.append(value if whole else "$(")
        i = end
    return i, configs, chdir


# A word that sets a variable, as `X=1` or `X+=1` does, also an array element's
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(\[[^]]*\])?\+?=")
# The shell's own words after which a command's program stands, as `then` in `then $GIT commit`; a wrapper such as
# env or timeout is a program of its own, whose program is a minor (ADR 0028)
PROGRAM_PREFIXES = frozenset(("!", "{", "if", "then", "else", "elif", "while", "until", "do", "time", "nohup"))
# git's own options that take no value; GIT_OPTIONS_WITH_VALUE take one
GIT_FLAGS = frozenset(
    "-p --paginate -P --no-pager --bare --no-replace-objects --literal-pathspecs --glob-pathspecs "  # noqa: SIM905
    "--noglob-pathspecs --icase-pathspecs --no-optional-locks --no-advice --no-lazy-fetch".split()
)


def unread(word: Word) -> bool:
    """Whether the guard can't read a word: a variable, or a `$(...)` or backquotes that start one."""
    return word.text in ("$(", "`") if word.op else re.search(r"[$`]", word.text) is not None


def _parens_at(found: list[Word], i: int) -> bool:
    """Whether a function's `()` stands at found[i]."""
    pair = found[i : i + 2]
    return [w.text for w in pair] == ["(", ")"] and all(w.op for w in pair)


def program_at(found: list[Word], i: int = 0) -> int:
    """Where the program of the command that starts at found[i] stands: after assignments, redirections, `(`, the
    shell's own words such as `then` or `time` and time's options, a function's `name()` and a case pattern, as in
    `x) $GIT commit`. The eighth round found the rule on hidden commits judging any word, an argument too."""
    while i < len(found):
        word, nxt = found[i], found[i + 1 : i + 3]
        if word.op and word.text == "(":
            i += 1
        elif word.op and word.text not in (")", "$(", "`"):
            i = _word_end(found, i + 1) if i + 1 < len(found) else i + 1  # a redirection and its target
        elif word.op:
            return i
        elif word.text in PROGRAM_PREFIXES:
            i += 1
            while word.text == "time" and i < len(found) and found[i].text.startswith("-") and not found[i].op:
                i += 1
        elif ASSIGNMENT.match(word.text):
            i = _word_end(found, i)
        elif word.text == "function":
            i += 4 if _parens_at(found, i + 2) else 2  # the keyword, the function's name and its `()` if written
        elif _parens_at(found, i + 1):
            i += 3  # a function's `name()`, whose body follows
        elif nxt[:1] and nxt[0].op and nxt[0].text == ")" and not unread(word):
            i += 2  # a case pattern, as `x)` on a line of its own
        elif word.text == "case":
            close = next((j for j in range(i + 1, len(found)) if found[j].op and found[j].text == ")"), len(found))
            i = close + 1
        else:
            return i
    return i


def hidden_git_commit(text: str) -> bool:
    """Whether a word the guard can't read, a variable, `$(...)` or backquotes, stands as the program of a command,
    or among git's own options after `git`, before the word commit, with only git's own options between, as in
    `$GIT commit`, `${GIT:-env git} -C x commit` or `git $opts commit`. A commit hidden any other way, as through a
    wrapper such as env, an alias, xargs or a subcommand in a variable, is a minor (ADR 0028): no reading of free
    shell finds them all, and CI and the person's merge see what such a commit holds."""
    found = shell_words(text)
    p = program_at(found)
    if p >= len(found):
        return False
    hidden = unread(found[p])
    if not hidden and (found[p].op or (found[p].text != "git" and not found[p].text.endswith("/git"))):
        return False
    i = _word_end(found, p)
    while i < len(found):
        word = found[i]
        if word.op and word.text not in ("(", ")", "$(", "`") and i + 1 < len(found):
            i = _word_end(found, i + 1)  # a redirection and its target
        elif unread(word):
            hidden, i = True, _word_end(found, i)  # `git $opts commit`
        elif word.op:
            break
        elif word.text in GIT_FLAGS or ("=" in word.text and word.text.partition("=")[0] in GIT_OPTIONS_WITH_VALUE):
            i = _word_end(found, i)
        elif word.text in GIT_OPTIONS_WITH_VALUE and i + 1 < len(found):
            i = _word_end(found, i + 1)  # its value, which may hold a variable: `git -C "$d" commit` is no plain one
        else:
            break
    return hidden and i < len(found) and not found[i].op and found[i].text == "commit"


def git_calls(text: str) -> list[GitCall]:
    """The git commands in one command's words, wherever `git` stands: after a wrapper such as `time`, in a group,
    or after git's own options. An alias is resolved, so `git ci` is a commit when `ci` stands for commit."""
    found = shell_words(text)
    calls: list[GitCall] = []
    p = program_at(found)
    first = _word_end(found, p) if p < len(found) else p
    if first > p and not found[first - 1].op and re.search(r"(^|/)git-commit$", found[first - 1].text):
        # git's own program for a commit, by its path, as in `$(git --exec-path)/git-commit` (the seventh round), also
        # after an assignment or `then` (the eighth)
        calls.append(GitCall("commit", found[first:], plain=False))
    for k, word in enumerate(found):
        if word.op or (word.text != "git" and not word.text.endswith("/git")):
            continue
        i, configs, chdir = _git_options(found, k + 1)
        if i >= len(found) or (found[i].op and found[i].text not in ("$(", "`")):
            continue
        # a subcommand from a substitution is `$(` or the backquote, which the guard can't read (a minor, ADR 0028),
        # kept so its -c is judged, as the eighth round found `git -c hook....enabled=false $(echo merge)` passed;
        # with a substitution glued on, as in `git push$(x)`, the subcommand is read as written
        sub, args = found[i].text, found[_word_end(found, i) :]
        alias = None if sub in GIT_BUILTINS else git_alias(sub, configs)
        if alias and alias.startswith("!"):
            calls.append(GitCall(alias, args, plain=False, configs=tuple(configs), chdir=tuple(chdir)))
            continue
        if alias and (expanded := shell_words(alias)):
            sub, args = expanded[0].text, [*expanded[1:], *args]
        plain = (
            word.text == "git"
            and k == 0  # no VAR=value either: GIT_INDEX_FILE or GIT_CONFIG_* would point the commit elsewhere
            and i == 1
            and alias is None
            and found[i].line == found[0].line
        )
        calls.append(GitCall(sub, args, plain, tuple(configs), tuple(chdir)))
    return calls


# Since git 2.54 hooks can live in git config, and prek 0.6 registers its hook there: hook.prek-managed-<event>.*
# and prek.managedHook. Setting one of those keys can switch the hook off, change its command or remove it, and so
# can removing or renaming the section that holds them, such as `git config --remove-section prek`.
HOOK_SETTING = re.compile(r"(hook|prek)\.", re.IGNORECASE)
HOOK_SECTION = re.compile(r"(hook|prek)(\.|$)", re.IGNORECASE)
# How `git config` changes or reads a key: its old options, also shortened as git allows, and the subcommands of
# git 2.46. An editor can change any key.
CONFIG_CHANGES = ("--add", "--replace-all", "--unset", "--unset-all", "--remove-section", "--rename-section", "--edit")
CONFIG_CHANGE_COMMANDS = frozenset(("set", "unset", "rename-section", "remove-section", "edit"))
CONFIG_READS = frozenset(
    ("--get", "--get-all", "--get-regexp", "--get-urlmatch", "--get-color", "--get-colorbool", "--list", "-l")
)
CONFIG_READ_COMMANDS = frozenset(("get", "list"))
# Options of `git config` that take the next word as their value
CONFIG_WITH_VALUE = frozenset(("-f", "--file", "--blob", "--type", "--default", "--comment", "--value"))


def abbreviates(given: str, names: Iterable[str], shortest: int = 3) -> bool:
    """Whether a long option as typed, without its `=value`, is one of these names or a prefix git takes for one."""
    given = given.partition("=")[0]
    return given.startswith("--") and len(given) >= shortest and any(name.startswith(given) for name in names)


def sets_a_hook(call: GitCall) -> bool:
    """Whether a git command sets or removes a hook that git config holds: `-c hook.<name>.enabled=false` before any
    subcommand, or `git config` that changes such a key or its section, in any scope and spelling. Reading one, as
    `git config --get` or `git config list` do, changes nothing."""
    if any(HOOK_SETTING.match(setting) for setting in call.configs):
        return True
    args = argv(call.args) if call.sub == "config" else []
    return any(HOOK_SECTION.match(arg) for arg in args) and config_changes(args)


def config_changes(args: list[str]) -> bool:
    """Whether `git config` with these arguments changes a key or a section rather than reads one."""
    names, i = [], 0
    while i < len(args):
        arg = args[i]
        i += 1
        if arg in CONFIG_WITH_VALUE:
            i += 1
        elif not arg.startswith("-"):
            names.append(arg)
    if "-e" in args or any(abbreviates(arg, CONFIG_CHANGES, 4) for arg in args):
        return True
    if names[:1] and names[0] in CONFIG_CHANGE_COMMANDS:
        return True
    if (names[:1] and names[0] in CONFIG_READ_COMMANDS) or any(arg.partition("=")[0] in CONFIG_READS for arg in args):
        return False
    return len(names) != 1  # `git config <key>` reads the key; `git config <key> <value>` sets it


def runs_commit(text: str, depth: int = 0) -> bool:
    """Whether one command runs `git commit`: directly, through an alias, or in a shell alias's code."""
    for call in git_calls(text):
        if call.sub == "commit":
            return True
        if call.sub.startswith("!") and depth < NESTING and runs_commit(call.sub[1:], depth + 1):
            return True
    return False


# The options a commit may take (read_commit), and whether each takes a value: the message, staging the tracked
# changes, a sign-off, a quiet run, the author and a trailer. Anything else is refused, as git reads some of them, such
# as --no-message or --no-all, in ways that undo what the gate read (ADR 0028).
COMMIT_LONG = {
    "--message": True,
    "--all": False,
    "--signoff": False,
    "--quiet": False,
    "--author": True,
    "--trailer": True,
}
COMMIT_SHORT = {"m": True, "a": False, "s": False, "q": False}
COMMIT_OPTION = (
    "A commit takes only -m/--message, -a/--all, -s/--signoff, -q/--quiet, --author and --trailer, spelled out, so the "
    "guard and the gate read what git does (ADR 0028); `{option}` isn't one of them."
)
# Short options of git commit that take a value: the rest of their group, or the next word
COMMIT_VALUE_FLAGS = "mFCct"
COMMIT_LONG_WITH_VALUE = frozenset(
    (
        "--message",
        "--file",
        "--author",
        "--date",
        "--cleanup",
        "--fixup",
        "--squash",
        "--trailer",
        "--template",
        "--reuse-message",
        "--reedit-message",
        "--pathspec-from-file",
    )
)
NO_VERIFY = "Never skip the git hooks: -n and --no-verify, also shortened or in a group such as -anm, skip them."
AMEND = "Don't amend, also shortened as --am: each task is one new commit through the gate."
# A path makes git commit that file as it is in the working tree, and -o, -i, -p, --interactive and a pathspec file
# choose content too: the commit would hold other content than the diff that was verified and reviewed.
ONLY_THE_INDEX = (
    "Commit what is staged, as it is: no path after the message, and no -o/--only, -i/--include, -p/--patch, "
    "--interactive or --pathspec-from-file. They make git commit other content than the diff that was verified and "
    "reviewed."
)
OWN_SUBJECT = "No --fixup or --squash: git then writes a subject of its own in place of the one the gate read."
COMMIT_PICKS = ("--only", "--include", "--interactive", "--patch", "--pathspec-from-file", "--pathspec-file-nul")
COMMIT_OWN_SUBJECT = ("--fixup", "--squash")


COMMIT_FORM = (
    "Commit in the one form the guard and the gate read for certain (ADR 0028): `git commit -m '<message>'`, "
    '`git commit -m "<message with no unescaped $ or backquote>"`, or `git commit -m "$(cat <<\'EOF\' ...)"` '
    'with the delimiter alone on the line before `)"`, and nothing else in the command.'
)
COMMIT_AS_WRITTEN = (
    "Write `git commit` as it is at the start of the command, unquoted, with one space between the two words and a "
    "space after them: the commit gate's hook runs on that text (ADR 0028)."
)


def commit_as_written(command: str) -> bool:
    """Whether a command starts with `git commit` as the commit gate's hook sees it, `Bash(git commit *)`: nothing
    before it, one space between the words and a space after them. The fifth round of the phase 0 gate found a tab
    after commit, or a newline before git, let through, for which the hook may not run."""
    return re.match(r"git commit(?: |$)", command) is not None


_COMMIT_PLAIN = re.compile(r"[A-Za-z0-9_./:=@%+,^~-]+")
_COMMIT_REDIRECT = re.compile(r"2>&1|[12]?(?:>>|>\||>)[ \t]*[A-Za-z0-9_./:=@%+,^~-]+")
_COMMIT_HEREDOC = re.compile(r"\"\$\(cat <<'([A-Za-z_][\w.-]*)'\n")


def commit_form(command: str) -> list[str] | None:
    """The words git gets from a commit command, if the command has only the forms the guard and the gate read for
    certain: plain words, text in single quotes, text in double quotes with no unescaped $ or backquote, a message
    written as `"$(cat <<'EOF' ... EOF)"`, which prints the heredoc as it is, and redirections, which `alone` judges.
    None for anything else. It reads the command as written: the phase 0 gate's third round found that an unquoted
    `$(cat <<'EOF' ...)` hid `-n` or a path, and the fourth that joining lines before reading the heredoc let a
    backslash at a line's end hide its delimiter, where bash keeps the backslash. A line continuation may stand only
    between words: inside one, bash joins it to the next line, so `--a\\⏎men` is `--amen` and `x=\\⏎~` a home
    folder's path, and after a redirection's target it goes on with the target (the fifth and sixth rounds). Only
    bash's blanks, spaces, tabs and newlines, are taken off the ends, as a carriage return is part of a word."""
    text = command.strip(" \t\n")
    said: list[str] = []
    word: list[str] | None = None
    i = 0
    while i < len(text):
        if text.startswith("\\\n", i):  # a line continuation, which may stand only between words
            if word is not None and text[i + 2 : i + 3] not in (" ", "\t"):
                return None  # inside a word, which goes on with the next line
            i += 2
            continue
        if text[i] in " \t":
            if word is not None:
                said.append("".join(word))
                word = None
            i += 1
            continue
        part = _commit_part(text, i, word is None)
        if part is None:
            return None  # $, a backquote, a backslash, a pattern, a separator, a comment or an open quote
        kind, value, i = part
        if kind == "message":
            said.append(value)
        elif kind == "word":
            word = [*(word or []), value]
    if word is not None:
        said.append("".join(word))
    return said


def _commit_part(text: str, i: int, starts_word: bool) -> tuple[str, str, int] | None:
    """The part of a commit command at i: ("message", what `"$(cat <<'EOF' ...)"` prints, end), a redirection, or a
    piece of a word (plain text, or what a pair of quotes holds); None for anything the form doesn't take."""
    if starts_word and (message := _commit_heredoc(text, i)):
        return "message", *message
    if starts_word and (redirect := _COMMIT_REDIRECT.match(text, i)):
        if text[redirect.end() : redirect.end() + 1] not in ("", " ", "\t"):
            return None  # the target goes on, as in `> /tmp/x'-a'` or `> /tmp/x\\⏎-a`, and git gets no -a
        return "redirect", redirect.group(0), redirect.end()
    if text[i] == "'":
        close = text.find("'", i + 1)
        return None if close == -1 else ("word", text[i + 1 : close], close + 1)
    if text[i] == '"':
        return _commit_double_quoted(text, i + 1)
    return _commit_plain(text, i, starts_word)


def _commit_plain(text: str, i: int, starts_word: bool) -> tuple[str, str, int] | None:
    """Plain text of a commit's word at i, with no `~` where bash would put in a home folder instead."""
    plain = _COMMIT_PLAIN.match(text, i)
    if plain is None:
        return None
    value = plain.group(0)
    if (starts_word and value.startswith("~")) or "=~" in value or ":~" in value:
        return None
    return "word", value, plain.end()


def _commit_double_quoted(text: str, i: int) -> tuple[str, str, int] | None:
    """What double quotes hold from i to their end, as the shell reads it: a backslash keeps a `"`, `\\`, `$` or
    backquote as it is, and stays before any other character. None for an unescaped `$` or backquote, which would
    run or expand something, and for a quote that never closes."""
    out, n = [], len(text)
    while i < n:
        c = text[i]
        if c == "\\" and i + 1 < n:
            nxt = text[i + 1]  # a backslash before a newline takes both out
            out.append("" if nxt == "\n" else nxt if nxt in '"\\$`' else text[i : i + 2])
            i += 2
        elif c == '"':
            return "word", "".join(out), i + 1
        elif c in "$`":
            return None
        else:
            out.append(c)
            i += 1
    return None


def _commit_heredoc(text: str, i: int) -> tuple[str, int] | None:
    """A message written as `"$(cat <<'EOF' ... EOF)"` at i, with the delimiter alone on its line and `)"` right after
    it: (what it prints, where it ends). $(...) drops the trailing newlines."""
    heredoc = _COMMIT_HEREDOC.match(text, i)
    if heredoc is None:
        return None
    lines, j = [], heredoc.end()
    while (end := text.find("\n", j)) != -1:
        line, j = text[j:end], end + 1
        if line == heredoc.group(1):
            closed = text.startswith(')"', j) and text[j + 2 : j + 3] in ("", " ", "\t")
            return ("\n".join(lines).rstrip("\n"), j + 2) if closed else None
        if early_delimiter(line, heredoc.group(1)):
            return None  # bash would end the message here, and read the rest of the line as the command's
        lines.append(line)
    return None


MESSAGE_ELSEWHERE = "Pass the message with -m, so the gate can read it."
COMMIT_MESSAGE_ELSEWHERE = ("--file", "--edit", "--template", "--reuse-message", "--reedit-message")


def commit_flag_problems(args: list[str]) -> list[str]:
    """What in `git commit`'s arguments skips the hooks, amends, or commits other content or another subject than
    the gate checked (see read_commit)."""
    return read_commit(args)[2]


def read_commit(args: list[str]) -> tuple[list[str], bool, list[str]]:
    """git commit's arguments, read once for the guard and the gate alike: the -m messages in order, whether -a or
    --all stages tracked changes, and what's wrong with them. A commit takes only the options in COMMIT_LONG and
    COMMIT_SHORT, spelled out, alone or as a group of short ones such as -am: the fifth round of the phase 0 gate
    found that git reads `--no-message` and `--no-all` as undoing what the gate had read, and the fourth that the
    gate's own loop took the `-a` of `--trailer -a` for --all. An option's value, such as a message, is no option and
    no path; any other word is a path, which commits other content than the index."""
    messages: list[str] = []
    stage_all = False
    problems: list[str] = []
    i = 0
    while i < len(args):
        arg = args[i]
        i += 1
        if arg.startswith("--") and arg != "--":
            name, equals, value = arg.partition("=")
            takes = COMMIT_LONG.get(name)
            if takes is None or (equals and not takes):
                problems.append(_commit_refusal(name))
                i += 1 if not equals and abbreviates(name, COMMIT_LONG_WITH_VALUE) else 0
                continue
            if takes and not equals:
                value, i = (args[i] if i < len(args) else ""), i + 1
            messages += [value] if name == "--message" else []
            stage_all = stage_all or name == "--all"
        elif arg.startswith("-") and len(arg) > 1 and arg != "--":
            for pos in range(1, len(arg)):  # a group of short options, such as -am, or -mfix with its value
                flag, rest = arg[pos], arg[pos + 1 :]
                if flag not in COMMIT_SHORT:
                    problems.append(_commit_refusal("-" + flag))
                    i += 1 if flag in COMMIT_VALUE_FLAGS and not rest else 0
                    break
                stage_all = stage_all or flag == "a"
                if COMMIT_SHORT[flag]:  # -m: the rest of the group, or the next word
                    messages.append(rest or (args[i] if i < len(args) else ""))
                    i += 0 if rest else 1
                    break
        else:
            problems.append(ONLY_THE_INDEX)  # a path, or `--` before paths
            if arg == "--":
                break
    return messages, stage_all, list(dict.fromkeys(problems))


def _commit_refusal(option: str) -> str:
    """Why a commit may not take an option outside COMMIT_LONG and COMMIT_SHORT: the reason of the ones that skip the
    hooks, amend or commit other content or another subject, and else that it isn't listed."""
    if option == "-n" or (len(option) >= len("--no-veri") and "--no-verify".startswith(option)):
        return NO_VERIFY
    if len(option) >= len("--am") and "--amend".startswith(option):
        return AMEND
    if option in ("-o", "-i", "-p") or abbreviates(option, COMMIT_PICKS):
        return ONLY_THE_INDEX
    if abbreviates(option, COMMIT_OWN_SUBJECT):
        return OWN_SUBJECT
    if option in ("-F", "-C", "-c", "-t", "-e") or abbreviates(option, COMMIT_MESSAGE_ELSEWHERE, 4):
        return MESSAGE_ELSEWHERE
    return COMMIT_OPTION.format(option=option)


# --- the project's environment ---------------------------------------------------------------


def project_environment() -> Path:
    """The virtual environment uv uses here: UV_PROJECT_ENVIRONMENT, read from the root as uv does, or .venv.

    The devcontainer sets the variable. The checkout's .venv then belongs to the host and can't run in the container."""
    return ROOT / (os.environ.get("UV_PROJECT_ENVIRONMENT") or ".venv")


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
    ".devcontainer.json",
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


def staged_standins() -> list[str]:
    """Stand-ins the next commit would add or empty. Only the index tells: the sandbox takes the file away again."""
    base = "HEAD" if has_head() else EMPTY_TREE
    staged = git("diff", "--cached", "--name-only", "--no-renames", "--diff-filter=d", base, "--", *SANDBOX_STANDINS)
    return [p for p in staged.splitlines() if p in SANDBOX_STANDINS and git("cat-file", "-s", f":{p}").strip() == "0"]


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


START_TASK = "typing /implement-task {} as the very first characters of a message"


def done_at_head(tid: str) -> bool:
    """Whether the task's commit has landed: HEAD's copy of its task file says done."""
    text = file_at("HEAD", f"{policy()['paths']['tasks_dir']}/{tid}.md")
    return text is not None and parse_front_matter(text)[0].get("status") == "done"


def branch_task() -> str | None:
    """The task the current branch is for, such as P0-09 on task/P0-09 (implement-task step 1)."""
    named = re.fullmatch(policy()["commit"]["branch"], branch())
    return named["task"] if named else None


def task_problem() -> str | None:
    """Why nothing may be filed or checked under the active task now, or None.

    P0-09's test snapshot and red run were filed under P0-08: the message that started P0-09 didn't
    begin with /implement-task, so the active task stayed on one that was already done. A committed task
    stays open on its own branch, task/<id>, until the person merges it: when its pull request's CI fails,
    /fix-ci fixes it there with the same records, tests and reviewers.
    """
    tid, named = active_task(), branch_task()
    if named and named != tid:
        switch = (
            f"Work on {tid} on its own branch, task/{tid} (implement-task step 1), or the person"
            if tid
            else "The person"
        )
        return (
            f"The branch is {branch()}, but the active task is {tid or 'none'}, so nothing is filed or checked. "
            f"{switch} makes {named} the active task by {START_TASK.format(named)}."
        )
    if tid and named != tid and done_at_head(tid):
        return (
            f"{tid} is done and committed, so nothing more is filed or checked under it. The person starts "
            f"the next task by {START_TASK.format('<id>')}."
        )
    return None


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


# A ticket id, as the section 8 ban on skips without one reads it: BUG-123, or a task id such as P0-12
TICKET = re.compile(r"\b[A-Z][A-Z0-9]+-\d+\b")


def _marks(nodes: Iterable[ast.AST]) -> list[ast.AST]:
    """The skip and xfail markers and calls among these nodes, each once: a call such as `pytest.mark.skipif(...)`,
    or a marker without one, such as `@pytest.mark.skip`, but not the call's own name."""
    nodes = list(nodes)
    names = {id(node.func) for node in nodes if isinstance(node, ast.Call) and _is_skip(node)}
    return [node for node in nodes if _is_skip(node) and id(node) not in names]


def _mark_tickets(mark: ast.AST) -> list[str]:
    """The ticket ids in the text of one skip or xfail, such as in its reason; a marker without a call has none."""
    texts = (n.value for n in ast.walk(mark) if isinstance(n, ast.Constant) and isinstance(n.value, str))
    return sorted({ticket for text in texts for ticket in TICKET.findall(text)}) if isinstance(mark, ast.Call) else []


def _tickets(nodes: Iterable[ast.AST]) -> set[str]:
    """The ticket ids in the text of the skip and xfail calls among these nodes, such as in a reason."""
    return {ticket for mark in _marks(nodes) for ticket in _mark_tickets(mark)}


def _each_mark_tickets(nodes: Iterable[ast.AST]) -> list[list[str]]:
    """The tickets of each skip or xfail among these nodes: the second round of the phase 0 gate found that a skip
    without one passed next to one the plan accepted, as their tickets were pooled."""
    return [_mark_tickets(mark) for mark in _marks(nodes)]


FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef


def _helpers(tree: ast.Module) -> list[FunctionNode]:
    """The functions that aren't tests: module-level helpers and fixtures, and the same inside test classes."""
    found: list[FunctionNode] = []
    for stmt in tree.body:
        body = stmt.body if isinstance(stmt, ast.ClassDef) and stmt.name.startswith("Test") else [stmt]
        found += [n for n in body if isinstance(n, FunctionNode) and not n.name.startswith("test")]
    return found


def _skipping_names(tree: ast.Module) -> dict[str, list[list[str]]]:
    """Module-level names that skip the tests that use them, with the tickets of each of their skips: a marker kept
    in a variable, or a helper or fixture that holds a skip, such as `def needs_docker(): pytest.skip(...)`."""
    names = {fn.name: _each_mark_tickets(ast.walk(fn)) for fn in _helpers(tree) if any(map(_is_skip, ast.walk(fn)))}
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign | ast.AnnAssign) and any(map(_is_skip, ast.walk(stmt))):
            targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
            names |= {t.id: _each_mark_tickets(ast.walk(stmt)) for t in targets if isinstance(t, ast.Name)}
    return names


def _used(node: FunctionNode, names: Iterable[str]) -> set[str]:
    """Which of those names a test uses: in its body or decorators, as a fixture argument or in usefixtures."""
    names = set(names)
    if not names:
        return set()
    args = node.args
    used = {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}
    used |= {a.arg for a in (*args.posonlyargs, *args.args, *args.kwonlyargs)}
    for deco in node.decorator_list:
        if isinstance(deco, ast.Call) and _name(deco) == "usefixtures":
            used |= {a.value for a in deco.args if isinstance(a, ast.Constant) and isinstance(a.value, str)}
    return used & names


def _code_hash(node: FunctionNode) -> str:
    """A test's hash without its docstring: a reworded docstring changes no test."""
    bare = copy.copy(node)
    bare.body = _without_docstring(node.body) or [ast.Pass()]
    return sha(ast.dump(bare))


def test_signature(source: str) -> dict[str, dict[str, Any]]:
    """Per test function: its assertions, skip or xfail markers, the tickets they name and a formatting-blind hash.

    `skips` counts the markers and calls in the test itself and in its classes' decorators and bodies,
    `helper_skips` its uses of a module-level name that skips (see _skipping_names); each name counts once, so using
    the same fixture more often isn't a new skip. `<module>` counts the skips outside any function and class, and
    `<helpers>` those inside the helpers and fixtures, so a skip added to one of them is seen too. A fixture from a
    conftest.py elsewhere stays out of sight here; `just verify` compares each test's outcome with the red run's for
    that. A test in a nested class is named with every class, as pytest names it: `TestA::TestB::test_c`.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return {}
    found: dict[str, dict[str, Any]] = {}
    skipping = _skipping_names(tree)
    defs = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)

    def visit(body: list[ast.stmt], prefix: str = "", inherited: tuple[ast.AST, ...] = ()) -> None:
        for node in body:
            if isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
                marks = [n for deco in node.decorator_list for n in ast.walk(deco)]
                marks += [n for stmt in node.body if not isinstance(stmt, defs) for n in ast.walk(stmt)]
                visit(node.body, f"{prefix}{node.name}::", (*inherited, *marks))
            elif isinstance(node, FunctionNode) and node.name.startswith("test"):
                inner = list(ast.walk(node))
                used = _used(node, skipping)
                each = _each_mark_tickets((*inherited, *inner)) + [t for name in sorted(used) for t in skipping[name]]
                found[prefix + node.name] = {
                    "asserts": sum(map(_is_assert, inner)),
                    "assertions": sorted(ast.unparse(n) for n in inner if _is_assert(n)),
                    "skips": sum(map(_is_skip, (*inherited, *inner))),
                    "helper_skips": len(used),
                    "tickets": sorted({ticket for tickets in each for ticket in tickets}),
                    "skip_tickets": sorted(each),
                    "hash": _code_hash(node),
                }

    visit(tree.body)
    outside = [n for stmt in tree.body if not isinstance(stmt, defs) for n in ast.walk(stmt)]
    found["<module>"] = {
        "asserts": 0,
        "assertions": [],
        "skips": sum(map(_is_skip, outside)),
        "tickets": sorted(_tickets(outside)),
        "skip_tickets": sorted(_each_mark_tickets(outside)),
        "hash": "",
    }
    in_helpers = [n for fn in _helpers(tree) for n in ast.walk(fn)]
    found["<helpers>"] = {
        "asserts": 0,
        "assertions": [],
        "skips": sum(map(_is_skip, in_helpers)),
        "tickets": sorted(_tickets(in_helpers)),
        "skip_tickets": sorted(_each_mark_tickets(in_helpers)),
        "hash": "",
    }
    return found


test_signature.__test__ = False  # type: ignore[attr-defined]  # not a pytest test


def gained_skip(old: dict[str, Any], new: dict[str, Any]) -> bool:
    """More skips in the test itself, or more uses of a name that skips. A signature from before the kit counted
    those uses has no `helper_skips`, and then only the first count compares."""
    if new.get("skips", 0) > old.get("skips", 0):
        return True
    return "helper_skips" in old and new.get("helper_skips", 0) > old["helper_skips"]


GAINED_SKIP = "gained a skip or xfail"
NAME_THE_SKIP = (
    'A skip the person accepts names its ticket in its reason, such as `reason="needs bash (P0-12)"`, and one '
    "sentence of the task's Plan names it, says skip and gives the same ticket: `<path>::<test>`, or "
    "`<path>::<module>` for one outside any test. Then the person approves the plan again."
)
# The word a plan item uses for the skip it accepts
SKIP_WORD = re.compile(r"\b(skip\w*|xfail\w*)\b", re.IGNORECASE)
Accepted = Callable[[str, str, dict[str, Any]], bool]


def no_skip_accepted(path: str, name: str, info: dict[str, Any]) -> bool:
    return False


def plan_text(tid: str) -> str:
    """The task's Plan section, the text a person approves."""
    path = task_path(tid)
    if not path.exists():
        return ""
    return md_section(parse_front_matter(path.read_text(encoding="utf-8"))[1], "Plan")


def plan_statements(text: str) -> list[str]:
    """The Plan's sentences, each on one line: a list item or paragraph may span lines, and a sentence ends at a
    full stop, question or exclamation mark followed by a space, as a person reads it."""
    items: list[list[str]] = []
    for line in text.splitlines():
        if not line.strip():
            items.append([])
        elif not items or re.match(r"\s*([-*+]|\d+[.)])\s", line):
            items.append([line.strip()])
        else:
            items[-1].append(line.strip())
    return [sentence for item in items if item for sentence in re.split(r"(?<=[.!?])\s+", " ".join(item))]


def skips_the_plan_names(tid: str | None) -> Accepted:
    """Which gained skips the person accepted: those of a test whose every skip names in its reason a ticket that one
    sentence of the approved plan gives, where it names the test as `<path>::<name>` and says skip or xfail.

    P0-12 needed four skips that never fire on Linux, for Windows and for a project without .github/. The person
    had approved them in the plan, but the gate couldn't tell, so the person had to commit around it. The phase 0
    gate found that any mention passed, also one that named the test as proof of the change, and that no ticket
    was needed, though section 8 asks for one. A name must stand whole, so `test_a` doesn't cover `test_a_b`.
    `<module>` and `<helpers>` name the skips outside any test.
    """
    if not tid or not is_approved(tid):
        return no_skip_accepted
    statements = plan_statements(plan_text(tid))

    def accepted(path: str, name: str, info: dict[str, Any]) -> bool:
        node = re.compile(rf"(?<![\w./-]){re.escape(f'{path}::{name}')}(?![\w\[])")
        each = info.get("skip_tickets") or [info.get("tickets", [])]  # a snapshot from before skip_tickets
        for said in statements:
            named = set(TICKET.findall(said))
            if node.search(said) and SKIP_WORD.search(said) and all(named & set(tickets) for tickets in each):
                return True
        return False

    return accepted


def weakened(
    old: dict[str, dict[str, Any]],
    new: dict[str, dict[str, Any]],
    accepted: Callable[[str, dict[str, Any]], bool] = lambda name, info: False,
) -> list[str]:
    problems = []
    for name, before in old.items():
        after = new.get(name)
        if after is None:
            problems.append(f"{name} was removed")
            continue
        if after["asserts"] < before["asserts"]:
            problems.append(f"{name} lost assertions ({before['asserts']} -> {after['asserts']})")
        if gained_skip(before, after) and not accepted(name, after):
            problems.append(f"{name} {GAINED_SKIP}")
    return problems


def changed_since_red(
    red: dict[str, dict[str, Any]],
    files: dict[str, Any],
    accepted: Accepted = no_skip_accepted,
    unrun: dict[str, dict[str, str]] | None = None,
    scaffolds: dict[str, str] | None = None,
) -> list[str]:
    """What a red run never saw, comparing its tests with the snapshot's.

    A test that kept every assertion it had in the red run still fails on the code before the
    change, so more assertions are fine. A test added, removed, rewritten or newly skipped since
    needs a red run of its own, unless the approved plan names the skip (`accepted`). `<module>`
    and `<helpers>` aren't tests: they only count skips, and a red run from before the kit counted
    `<helpers>` has nothing to compare it with.

    The red run takes only the new and changed tests of a file that already existed. `unrun` holds the hashes of the
    other tests it didn't run, and `scaffolds` the helpers and fixtures of such a file as the red run saw them:
    since the phase 0 gate, a change to either after the red run needs a red run of its own too, as nothing has
    seen the changed test, or the old tests that use the changed helper, fail.
    """
    unrun, scaffolds = unrun or {}, scaffolds or {}
    problems = []
    for path in sorted(set(red) | set(files)):
        before = red.get(path, {})
        info = files.get(path) or {}
        after = info.get("functions", {})
        not_run = unrun.get(path, {})
        tests_before = {n for n in before if not n.startswith("<")}
        tests_after = {n for n in after if not n.startswith("<")}
        added = tests_after - tests_before - set(not_run)
        problems.extend(f"{path}::{n} was added after the red run" for n in sorted(added))
        problems.extend(f"{path}::{n} was removed after the red run" for n in sorted(tests_before - tests_after))
        problems.extend(
            f"{path}::{n} changed after the red run, which didn't run it"
            for n in sorted(set(not_run) & tests_after)
            if after[n].get("hash") != not_run[n]
        )
        if path in scaffolds and info.get("scaffold") not in (None, scaffolds[path]):
            problems.append(
                f"{path}: its helpers or fixtures changed after the red run, which left some of its tests out"
            )
        for name in sorted(set(before) & set(after)):
            old, new = before[name], after[name]
            if "assertions" not in old or Counter(old["assertions"]) - Counter(new.get("assertions", [])):
                problems.append(f"{path}::{name} lost or changed an assertion it had in the red run")
            if gained_skip(old, new) and not accepted(path, name, new):
                problems.append(f"{path}::{name} {GAINED_SKIP} after the red run")
    return problems


def _without_docstring(body: list[ast.stmt]) -> list[ast.stmt]:
    first = body[0] if body else None
    value = first.value if isinstance(first, ast.Expr) else None
    is_doc = isinstance(value, ast.Constant) and isinstance(value.value, str)
    return body[1:] if is_doc else body


def scaffold_hash(source: str, imports: bool = True) -> str:
    """A test file without its tests and docstrings: imports, constants, helpers, fixtures, the rest of each class.

    The red run takes only the new and changed tests of a file that already existed while this stays the same, so
    the tests it already had may pass; when it changes, they may behave differently, and the whole file runs.
    Without `imports`, the module's import statements are left out too: the test-writer's snapshot keeps that hash,
    so the commit gate sees a helper or fixture change after a red run that left old tests out, but not the import
    that a skip marker needs, such as P0-12's `import sys`.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return sha(source)

    def strip(body: list[ast.stmt]) -> list[ast.stmt]:
        kept: list[ast.stmt] = []
        for node in _without_docstring(body):
            if isinstance(node, FunctionNode) and node.name.startswith("test"):
                continue
            if not imports and isinstance(node, ast.Import | ast.ImportFrom):
                continue
            if isinstance(node, FunctionNode):
                node.body = _without_docstring(node.body) or [ast.Pass()]
            elif isinstance(node, ast.ClassDef):
                node.body = strip(node.body) if node.name.startswith("Test") else _without_docstring(node.body)
            kept.append(node)
        return kept

    tree.body = strip(tree.body)
    return sha(ast.dump(tree))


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
                "scaffold": scaffold_hash(source, imports=False),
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
