#!/usr/bin/env python3
"""PreToolUse(Bash): refuse destructive git, skipped hooks, raw downloads, pip and shell writes to
guardrail or task files, and keep the reviewers and the verifier to their read-only command lists."""

from __future__ import annotations

import re
from typing import Any

from _lib import branch, decide, policy, read_event

SEPARATORS = re.compile(r"\s*(?:&&|\|\||;|\|&?|\n)\s*")


def segments(command: str) -> list[str]:
    return [s.strip() for s in SEPARATORS.split(command) if s.strip()]


def redirect_targets(command: str) -> list[str]:
    return [t.strip("'\"").removeprefix("./") for t in re.findall(r"(?<![<>&\d])>{1,2}\s*([^\s;&|<>]+)", command)]


def check(event: dict[str, Any]) -> tuple[str, str] | None:
    command = (event.get("tool_input") or {}).get("command", "")
    agent = event.get("agent_type") or ""
    rules = policy()["bash"]
    if agent in policy()["agents"]["readonly"]:
        allowed = rules["verifier_allow"] if agent == "verifier" else rules["readonly_allow"]
        for seg in segments(command):
            if re.search(rules["readonly_forbid"], seg) or not any(re.search(rx, seg) for rx in allowed):
                return "deny", (
                    f"{agent} only reads and runs its checks; `{seg[:80]}` is not on its list "
                    "in policy.toml [bash]. Report what you need instead of doing it."
                )
        return None
    for rule in rules["deny"]:
        if re.search(rule["regex"], command):
            return "deny", rule["why"]
    protected = rules["protected"]
    for target in redirect_targets(command):
        if any(target == p.rstrip("/") or target.startswith(p) for p in protected):
            return "deny", (
                f"Shell writes to {target} are refused. Edit it with Edit or Write, so the change "
                "is checked and a person approves it."
            )
    for seg in segments(command):
        if any(re.search(rx, seg) for rx in rules["write_commands"]) and any(p in seg for p in protected):
            return "deny", (
                "Shell commands may not change guardrail or task files (policy.toml [bash] protected). "
                "Use Edit or Write so the change is checked."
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
