"""P0-09: the commit gate refuses a commit that would add one of the sandbox's empty placeholders.

The placeholder is gone from the disk once the sandboxed command ends, so only the index shows that it was staged. The
gate also judges the index before the command runs, so a `git add` in the same command as the commit is refused.
"""

from __future__ import annotations

import re
from typing import Any

import pytest
from conftest import Repo, decision, git

COMMIT = "git commit -m 'feat(calc): add numbers [P1-01]'"


def reason(out: dict[str, Any]) -> str:
    return out.get("hookSpecificOutput", {}).get("permissionDecisionReason", "")


def stage_empty(repo: Repo, *names: str, keep: bool = True) -> None:
    """Stage empty files; with keep=False they then leave the disk, as a placeholder does."""
    for name in names:
        repo.write(name, "")
        git(repo.root, "add", "--", name)
        if not keep:
            (repo.root / name).unlink()


def reset_advised(text: str) -> set[str]:
    """The names that the `git reset -- ...` advice in a refusal covers."""
    commands = re.findall(r"git reset -- ([^`\n]+)", text)
    return {word.rstrip("`.,;:)") for command in commands for word in command.split()}


def listed_as_not_staged(text: str) -> str:
    return " ".join(line.partition("Not staged")[2] for line in text.splitlines())


@pytest.mark.parametrize("on_disk", [True, False], ids=["on-disk", "gone-from-disk"])
@pytest.mark.parametrize("name", [".bashrc", ".devcontainer.json"])
def test_a_staged_placeholder_is_refused_and_named(ready: Repo, name: str, on_disk: bool) -> None:
    """The refusal names the file and how to unstage it; a file of that name with content is not a placeholder."""
    stage_empty(ready, name, keep=on_disk)

    out = ready.gate(COMMIT)

    assert decision(out) == "deny"
    assert name in reset_advised(reason(out)), reason(out)
    assert name not in listed_as_not_staged(reason(out)), "that would advise staging it"
    ready.write(name, "# a real file\n")
    git(ready.root, "add", "--", name)
    assert reset_advised(reason(ready.gate(COMMIT))) == set()


def test_each_staged_placeholder_is_named_and_no_other_empty_file(ready: Repo) -> None:
    """Every placeholder is listed; an empty file of an ordinary name, such as a package marker, is left alone."""
    stage_empty(ready, ".mcp.json", ".zshrc", "pkg/sub/__init__.py")

    out = ready.gate(COMMIT)

    assert decision(out) == "deny"
    advised = reset_advised(reason(out))
    assert {".mcp.json", ".zshrc"} <= advised, reason(out)
    assert "pkg/sub/__init__.py" not in advised


def test_a_bookkeeping_commit_is_refused_too(repo: Repo) -> None:
    """A commit that changes only docs/progress still may not add a placeholder; one already in HEAD is not staged."""
    repo.write(".zshrc", "")
    git(repo.root, "add", "--", ".zshrc")
    git(repo.root, "commit", "-qm", "an empty file from before")
    repo.write("docs/progress/LOG.md", "# Log\n- P1-01 blocked\n")
    git(repo.root, "add", "--", "docs/progress/LOG.md")
    stage_empty(repo, ".bashrc", keep=False)

    out = repo.gate(COMMIT)

    assert decision(out) == "deny"
    advised = reset_advised(reason(out))
    assert ".bashrc" in advised, reason(out)
    assert ".zshrc" not in advised, "it is committed already, so this commit doesn't stage it"
    assert ".bashrc" not in listed_as_not_staged(reason(out))


@pytest.mark.parametrize(
    "add",
    [
        "git add -A && ",
        "git add --all; ",
        "git add pkg/calc.py && ",
        "git add -- pkg/calc.py\n",
        "git stage pkg/calc.py && ",
        "git -C . add pkg/calc.py && ",
    ],
    ids=["add-all", "add-all-long", "add-name", "add-on-the-line-before", "stage", "add-after-a-git-option"],
)
def test_git_add_and_git_commit_in_one_command_are_refused(ready: Repo, add: str) -> None:
    """The gate would judge the index before the add changes it; the commit on its own goes through."""
    out = ready.gate(add + COMMIT)

    assert decision(out) == "deny", add + COMMIT
    assert re.search(r"git (add|stage)", reason(out)), reason(out)
    assert decision(ready.gate(COMMIT)) is None
    assert decision(ready.gate("git commit -m 'docs: why git add comes first [P1-01]'")) is None


def test_unstaged_work_is_to_be_staged_by_name(ready: Repo) -> None:
    """`git add -A` would stage the placeholders where they are empty files, so the advice is to name each file."""
    ready.write("pkg/extra.py", "X = 1\n")

    text = reason(ready.gate(COMMIT))

    assert "Stage every change" in text
    assert "by name" in text, text
