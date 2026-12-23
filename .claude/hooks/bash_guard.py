#!/usr/bin/env python3
"""PreToolUse(Bash): refuse destructive git, skipped hooks, raw downloads, pip, reads of credential
files and shell writes to guardrail or task files, and keep the reviewers and the verifier to their
read-only command lists.

A command is judged as the shell would run it: quoted text and heredoc bodies stay with the command
that owns them, and the code passed to `sh -c` or fed to a shell heredoc is checked as a command too.
"""

from __future__ import annotations

import re
import shlex
from typing import Any

from _lib import branch, decide, policy, read_event

SEPARATORS = re.compile(r"\s*(?:&&|\|\||;|\|&?|\n)\s*")
HEREDOC = re.compile(r"<<(-?)[ \t]*(['\"]?)([A-Za-z_][\w.-]*)\2")
SHELL = re.compile(r"^(?:\S*/)?(?:ba|z|da|k)?sh$")
QUOTED_HINT = (
    " This guard also matches quoted text, such as a search pattern. If you were only searching, "
    "search for a shorter fragment that isn't a whole command."
)


def segments(command: str) -> list[str]:
    """Line by line, the strict split the read-only agents' allow-lists use."""
    return [s.strip() for s in SEPARATORS.split(command) if s.strip()]


Segment = tuple[str, str, str]


def split_shell(command: str) -> tuple[list[Segment], list[tuple[int, int]]]:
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


def protected_write(command: str, depth: int = 0) -> bool:
    rules = policy()["bash"]
    protected = rules["protected"]
    for target in redirect_targets(command):
        if any(target == p.rstrip("/") or target.startswith(p) for p in protected):
            return True
    for seg in segments(command):
        if any(re.search(rx, seg) for rx in rules["write_commands"]) and any(p in seg for p in protected):
            return True
    for group in pipelines(split_shell(command)[0]):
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


def redirect_targets(command: str) -> list[str]:
    return [t.strip("'\"").removeprefix("./") for t in re.findall(r"(?<![<>&\d])>{1,2}\s*([^\s;&|<>]+)", command)]


def in_quotes(spans: list[tuple[int, int]], pos: int) -> bool:
    return any(start < pos <= end for start, end in spans)


def check(event: dict[str, Any]) -> tuple[str, str] | None:
    command = (event.get("tool_input") or {}).get("command", "")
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
    for rule in rules["deny"]:
        if match := re.search(rule["regex"], command):
            return "deny", rule["why"] + (QUOTED_HINT if in_quotes(spans, match.start()) else "")
    for target in redirect_targets(command):
        if any(target == p.rstrip("/") or target.startswith(p) for p in rules["protected"]):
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
