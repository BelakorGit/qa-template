"""P0-09: what runs on a person's own machine is guarded like tools/gitleaks.py.

A person runs docker/check.sh outside the sandbox, and a devcontainer config can hold an initializeCommand, which runs
on the host when the container opens.
"""

from __future__ import annotations

import json

import pytest
from conftest import REPO, Repo, decision, git

TASK_FILE = "docs/progress/tasks/P1-01.md"
COMMIT = "git commit -m 'feat(calc): add numbers [P1-01]'"
RUNS_ON_THE_HOST = (
    "docker/check.sh",
    ".devcontainer/devcontainer.json",
    ".devcontainer/other/devcontainer.json",
    ".devcontainer.json",
)


@pytest.mark.parametrize("path", RUNS_ON_THE_HOST)
def test_editing_a_file_that_runs_on_the_host_asks(repo: Repo, path: str) -> None:
    """An approved task that lists the file still needs a person for the edit, because it is a guardrail."""
    repo.write(TASK_FILE, repo.read(TASK_FILE).replace('files: ["pkg/**"]', f'files: ["pkg/**", "{path}"]'))
    repo.prompt("/implement-task P1-01")
    repo.plan()
    repo.prompt("approve P1-01")
    assert decision(repo.edit("pkg/calc.py", "x = 1\n")) is None  # the task is approved and open for edits

    out = repo.edit(path, "x = 1\n")

    assert decision(out) == "ask"
    assert "guardrail file" in out["hookSpecificOutput"]["permissionDecisionReason"]


@pytest.mark.parametrize("path", RUNS_ON_THE_HOST)
def test_a_shell_write_to_a_file_that_runs_on_the_host_is_refused(repo: Repo, path: str) -> None:
    """These files change only through Edit or Write; reading them stays possible."""
    for command in (
        f"echo x > {path}",
        f"sed -i s/a/b/ {path}",
        f"rm {path}",
        f"python3 -c \"open('{path}', 'w')\"",
    ):
        assert decision(repo.bash(command)) == "deny", command
    for command in (f"cat {path}", f"git diff HEAD -- {path}"):
        assert decision(repo.bash(command)) is None, command


@pytest.mark.parametrize(
    "path",
    [
        ".devcontainer/devcontainer.json",
        ".devcontainer/other/devcontainer.json",
        ".devcontainer.json",
        ".dockerignore",
    ],
)
def test_a_change_to_the_devcontainer_or_the_build_context_needs_the_security_reviewer(repo: Repo, path: str) -> None:
    """What the devcontainer runs, and what may enter an image, gets a security review."""
    repo.write(path, "# changed\n")

    repo.hook("checks.py", {}, "reviewers")

    assert "security-reviewer" in repo.stdout.split()


def test_the_sandbox_keeps_what_runs_on_the_host_read_only() -> None:
    """No sandboxed command may rewrite the script a person runs or the devcontainer's config."""
    settings = json.loads((REPO / ".claude/settings.json").read_text(encoding="utf-8"))

    denied = set(settings["sandbox"]["filesystem"]["denyWrite"])

    assert {"docker/check.sh", ".devcontainer", ".devcontainer.json"} <= denied


def test_an_empty_devcontainer_json_is_a_placeholder_and_not_a_change(ready: Repo) -> None:
    """The sandbox puts an empty file at a protected path that is missing; a config with content still counts."""
    ready.write(".devcontainer.json", "")

    out = ready.gate(COMMIT)

    assert decision(out) is None, out  # the same diff as `just verify` and the reviews saw
    ready.write(".devcontainer.json", '{"initializeCommand": "true"}\n')
    git(ready.root, "add", "--", ".devcontainer.json")
    changed = ready.gate(COMMIT)
    assert decision(changed) == "deny"
    assert "No passing `just verify`" in changed["hookSpecificOutput"]["permissionDecisionReason"]
