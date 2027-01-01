"""P0-08: the git hooks are part of the gate, so the kit guards their files and refuses the ways around them."""

from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest
from conftest import REPO, Repo, decision

TASK_FILE = "docs/progress/tasks/P1-01.md"
# The files that can change what Gitleaks finds, and that no guard covers yet.
GITLEAKS_FILES = (".gitleaks.toml", ".gitleaksignore", "tools/gitleaks.py")
HOOK_FILES = (*GITLEAKS_FILES, ".pre-commit-config.yaml", "prek.toml")


@pytest.mark.parametrize("path", GITLEAKS_FILES)
def test_editing_a_gitleaks_file_asks_even_among_the_tasks_files(repo: Repo, path: str) -> None:
    """An approved task that lists the file still needs a person for the edit, because it is a guardrail."""
    repo.write(TASK_FILE, repo.read(TASK_FILE).replace('files: ["pkg/**"]', f'files: ["pkg/**", "{path}"]'))
    repo.prompt("/implement-task P1-01")
    repo.plan()
    repo.prompt("approve P1-01")
    assert decision(repo.edit("pkg/calc.py", "x = 1\n")) is None  # the task is approved and open for edits

    out = repo.edit(path, "x = 1\n")

    assert decision(out) == "ask"
    assert "guardrail file" in out["hookSpecificOutput"]["permissionDecisionReason"]


@pytest.mark.parametrize("path", HOOK_FILES)
def test_a_shell_write_to_a_hook_file_is_refused(repo: Repo, path: str) -> None:
    """The hooks' files change only through Edit or Write; reading them stays possible."""
    for command in (
        f"echo x > {path}",
        f"sed -i s/a/b/ {path}",
        f"rm {path}",
        f"python3 -c \"open('{path}', 'w')\"",
    ):
        assert decision(repo.bash(command)) == "deny", command
    for command in (f"cat {path}", f"git diff HEAD -- {path}", "python3 tools/gitleaks.py staged"):
        assert decision(repo.bash(command)) is None, command


@pytest.mark.parametrize("path", HOOK_FILES)
def test_a_change_to_a_hook_file_needs_the_security_reviewer(repo: Repo, path: str) -> None:
    """Every change to what the hooks run or read gets a security review."""
    repo.write(path, "# changed\n")
    repo.hook("checks.py", {}, "reviewers")
    assert "security-reviewer" in repo.stdout.split()


def test_the_sandbox_lets_prek_write_its_cache_and_keeps_the_gate_files_read_only() -> None:
    """prek can't start without its cache folder, and no sandboxed command may rewrite the scan or the hook config."""
    settings = json.loads((REPO / ".claude/settings.json").read_text(encoding="utf-8"))
    filesystem = settings["sandbox"]["filesystem"]
    assert "~/.cache/prek" in filesystem["allowWrite"]
    assert {"tools/gitleaks.py", ".pre-commit-config.yaml"} <= set(filesystem["denyWrite"])


# Each case: a command that gets around the hooks today, and its neighbours that must stay allowed.
AROUND_THE_HOOKS = {
    "n": (
        "git commit -n -m 'x [P1-01]'",
        [
            "git commit -m 'docs: show head -n 5 of the log [P1-01]'",
            # A commit is now the whole command (test_git_commands.py), so -n stands in a git log of its own.
            "git status --short && git log -n 5",
            "git commit -m \"$(cat <<'EOF'\ndocs: logs [P1-01]\n\nShow them with head -n 5.\nEOF\n)\"",
        ],
    ),
    "n-in-a-group": (
        "git commit -anm 'x [P1-01]'",
        ["git commit -am 'x [P1-01]'", "git commit -sqm 'x [P1-01]'"],
    ),
    # A commit takes only the options it lists since the fifth round, so the neighbours use listed ones.
    "no-veri": ("git commit --no-veri -m 'x [P1-01]'", ["git commit --signoff -m 'x [P1-01]'"]),
    "no-verif": ("git commit --no-verif -m 'x [P1-01]'", ["git commit --quiet -m 'x [P1-01]'"]),
    # A git option before commit is refused on its own now (test_git_commands.py), so the neighbours run other commands.
    "hooks-path-in-lower-case": (
        "git -c core.hookspath=/x/hooks commit -m 'x [P1-01]'",
        ["git -c user.name=Test log -1"],
    ),
    "include-path": (
        "git -c include.path=/x/config commit -m 'x [P1-01]'",
        ["git -c core.quotepath=false status --short"],
    ),
    "include-if": (
        "git -c includeIf.gitdir:/.path=/x/config commit -m 'x [P1-01]'",
        ["git -c user.email=test@example.com log -1"],
    ),
    # Since git 2.54 hooks can live in git config, and prek 0.6 registers its hook there (P0-12's CI).
    "hook-in-config-switched-off": (
        "git config --local hook.prek-managed-pre-commit.enabled false",
        ["git config --get user.name", "git config user.email test@example.com"],
    ),
    "hook-in-config-for-one-command": (
        "git -c hook.prek-managed-pre-commit.enabled=false merge main",
        ["git -c user.name=Test log -1"],
    ),
    "hook-command-changed": (
        "git config set HOOK.prek-managed-pre-commit.command true",
        ["git log --grep=hook.fix -n 1"],
    ),
    "hook-removed": (
        "git -C . config --remove-section hook.prek-managed-pre-commit",
        ["git -C . config --list --show-origin"],
    ),
    "prek-registration-removed": (
        "git config --global --unset-all prek.managedHook",
        ["git config --global --get core.editor"],
    ),
    # The phase 0 gate: the section as a whole, eval and interpreter code; and reading a hook's settings is fine
    "prek-section-removed": (
        "git config --remove-section prek",
        [
            "git config --get hook.prek-managed-pre-commit.command",
            "git config get hook.prek-managed-pre-commit.enabled",
            "git config --get-regexp '^hook\\.'",
            "git config hook.prek-managed-pre-commit.command",
            "git config --global --get-all prek.managedHook",
        ],
    ),
    "hook-section-renamed-shortened": (
        "git config --rename hook.prek-managed-pre-commit hook.off",
        ["git config --list --show-origin"],
    ),
    "hook-set-through-eval": ("eval 'git config hook.x.enabled false'", ["eval 'git config --get hook.x.enabled'"]),
    "hook-set-in-python": (
        "python3 -c \"import subprocess; subprocess.run(['git', 'config', 'hook.x.enabled', 'false'])\"",
        ["python3 -c \"import subprocess; subprocess.run(['git', 'config', 'user.name'])\""],
    ),
    "config-env": (
        "git --config-env=user.name=WHO commit -m 'x [P1-01]'",
        ["git --no-pager log -n 5"],
    ),
    "git-config-global": (
        "GIT_CONFIG_GLOBAL=/x/config git commit -m 'x [P1-01]'",
        ["GIT_AUTHOR_NAME=Test git log -1"],
    ),
    "git-config-count": (
        "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=user.name GIT_CONFIG_VALUE_0=x git commit -m 'x [P1-01]'",
        ["GIT_PAGER=cat git log -n 5"],
    ),
    "home": (
        "HOME=/x/home git commit -m 'x [P1-01]'",
        ["HOME=/x/home uv run pytest tests -q"],
    ),
    "xdg-config-home": (
        "XDG_CONFIG_HOME=/x/config git commit -m 'x [P1-01]'",
        ["XDG_CONFIG_HOME=/x/config uv run pytest tests -q"],
    ),
    "prek-allow-no-config": (
        "PREK_ALLOW_NO_CONFIG=1 git commit -m 'x [P1-01]'",
        ["git commit -m 'x [P1-01]'"],
    ),
    "prek-install": ("uv run prek install", ["uv run prek run --all-files"]),
    "prek-uninstall": ("uv run prek uninstall", ["uv run prek --version"]),
    "n-after-an-escaped-double-quote": (
        'git commit -m "it\\"s [P1-01]" -n',
        ['git commit -m "say \\"-n\\" twice [P1-01]"'],
    ),
    "n-after-an-escaped-single-quote": (
        "git commit -m it\\'s\\ [P1-01] -n",
        ['git commit -m "say \\"-n\\" twice [P1-01]"'],
    ),
    "n-after-a-redirect": (
        "git commit -m 'x [P1-01]' 2>&1 -n",
        ["git commit -m 'x [P1-01]' 2>&1", "git log -1 2>&1 | head -n 5"],
    ),
    "n-in-quotes": (
        "git commit -m 'x [P1-01]' \"-n\"",
        ['git commit -m "say \\"-n\\" twice [P1-01]"'],
    ),
    "path-variable": ("PATH=/x/bin git commit -m 'x [P1-01]'", ["PATH=/x/bin git status"]),
    "pythonpath-variable": (
        "PYTHONPATH=/x git commit -m 'x [P1-01]'",
        ["PYTHONPATH=/x uv run pytest tests -q"],
    ),
    "uv-variable": (
        "UV_PROJECT_ENVIRONMENT=/x git commit -m 'x [P1-01]'",
        ["UV_OFFLINE=1 uv run pytest tests -q"],
    ),
    "n-after-a-continuation": (
        "git commit -m 'x [P1-01]' \\\n-n",
        ["git commit -m 'x [P1-01]' \\\n  -m 'body'"],
    ),
    "n-after-an-indented-continuation": (
        "git commit -m 'x [P1-01]' \\\n  -n",
        ["git commit -m 'x [P1-01]' \\\n  -m 'body'"],
    ),
    "n-on-a-continued-line-before-the-message": (
        "git commit \\\n -n -m 'x [P1-01]'",
        ["git commit -m 'x [P1-01]' \\\n  -m 'body'"],
    ),
}

# Long or odd commands on which a pattern that backtracks takes seconds or never answers. The guard runs before every
# Bash command, so a slow rule stops all of them.
_PATHS = "docs/progress/tasks/P0-08.md tools/gitleaks.py"
SLOW_INPUTS = {
    "40-glued-redirects": "git commit -m x " + "12>&1" * 40 + " ",
    "two-long-paths": f"git commit -m 'x [P1-01]' -- {_PATHS}",
    "200-long-paths": "git commit -m 'x [P1-01]' -- " + " ".join([_PATHS] * 100),
    "long-message": 'git commit -m "' + "word -word " * 1000 + '"',
    "many-continuations": "git commit" + " \\\n  -m 'line'" * 200,
    "escaped-quotes-never-closed": 'git commit -m "' + 'say \\"-word\\" ' * 500,
    "300-commits": "git commit -m 'x [P1-01]'; " * 300,
}
LIMIT_SECONDS = 0.1
# Run in a child process, so that a hang ends with the child. It times check() alone, not the interpreter's start.
TIMED_CHECK = """
import json, sys, time
sys.path.insert(0, sys.argv[1])
import bash_guard

event = json.load(sys.stdin)
times = []
for _ in range(3):
    start = time.perf_counter()
    bash_guard.check(event)
    times.append(time.perf_counter() - start)
print(min(times))
"""


def _over_the_limit(repo: Repo, commands: dict[str, str]) -> dict[str, str]:
    """The commands on which the guard is too slow, each with what happened."""
    slow = {}
    for name, command in commands.items():
        event = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command}}
        try:
            child = subprocess.run(
                [sys.executable, "-c", TIMED_CHECK, str(repo.root / ".claude" / "hooks")],
                input=json.dumps(event),
                capture_output=True,
                text=True,
                check=False,
                timeout=3,
                env={**os.environ, "CLAUDE_PROJECT_DIR": str(repo.root), "PYTHONDONTWRITEBYTECODE": "1"},
            )
        except subprocess.TimeoutExpired:
            slow[name] = "no answer within 3 s"
            continue
        if child.returncode:
            slow[name] = f"the guard failed: {child.stderr.strip()[-300:]}"
        elif (took := float(child.stdout)) > LIMIT_SECONDS:
            slow[name] = f"{took * 1000:.0f} ms"
    return slow


@pytest.mark.parametrize(("refused", "allowed"), AROUND_THE_HOOKS.values(), ids=list(AROUND_THE_HOOKS))
def test_ways_around_the_git_hooks_are_refused(repo: Repo, refused: str, allowed: list[str]) -> None:
    """The guard refuses each way of skipping or moving the hooks, leaves ordinary git and prek commands alone,
    and answers long commands quickly."""
    assert decision(repo.bash(refused)) == "deny", refused
    for command in allowed:
        assert decision(repo.bash(command)) is None, command
    # The timing runs once, with the case of the rule that backtracks most easily.
    slow = _over_the_limit(repo, SLOW_INPUTS if refused == AROUND_THE_HOOKS["n"][0] else {})
    assert slow == {}, f"bash_guard takes over {LIMIT_SECONDS * 1000:.0f} ms on {', '.join(slow)}: {slow}"
