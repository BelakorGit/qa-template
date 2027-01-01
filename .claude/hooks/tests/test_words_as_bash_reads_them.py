"""The two forms ADR 0028 reads for certain, checked against bash itself: for a reviewer's command the guard lets
through, and for a commit the guard and the gate take, each program gets from bash the words they judged.

Every program here is a stand-in that writes down the words it got, and the commands hold nothing that could run
anything else, so no test changes a file but the stand-ins' notes. A command is run twice, once with every stand-in
succeeding and once with every one failing, so each command after an `&&` or an `||` runs in one of the two.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import Repo, decision

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from _lib import commit_form
from bash_guard import plain_commands

BASH = shutil.which("bash")
pytestmark = pytest.mark.skipif(BASH is None, reason="needs bash")

PROGRAMS = ("cat", "cd", "diff", "diff3", "echo", "find", "git", "grep", "head", "ls", "sort", "tail", "uv", "wc")
STAND_IN = '#!/bin/sh\nprintf \'%s\\0\' "${0##*/}" "$@" > "$QA_WORDS/$$"\nexit "$QA_EXIT"\n'


def bash_words(tmp: Path, command: str, programs: tuple[str, ...] = PROGRAMS) -> set[tuple[str, ...]]:
    """The words each stand-in got when bash ran the command: echo and cd are bash's own, so they are turned off."""
    bin_dir, notes = tmp / "bin", tmp / "notes"
    bin_dir.mkdir(exist_ok=True)
    notes.mkdir(exist_ok=True)
    for name in programs:
        stand_in = bin_dir / name
        stand_in.write_text(STAND_IN)
        stand_in.chmod(0o755)
    if "cat" not in programs and (cat := shutil.which("cat")):  # the real one, for a message's $(cat <<'EOF' ...)
        (bin_dir / "cat").symlink_to(cat)
    found: set[tuple[str, ...]] = set()
    for exit_code in ("0", "1"):
        env = {"PATH": str(bin_dir), "QA_WORDS": str(notes), "QA_EXIT": exit_code, "HOME": str(tmp), "LC_ALL": "C"}
        subprocess.run(
            [str(BASH), "--norc", "--noprofile", "-c", "enable -n cd echo\n" + command],
            env=env,
            cwd=tmp,
            capture_output=True,
            check=False,
            timeout=20,
        )
        for note in notes.iterdir():
            found.add(tuple(part.decode() for part in note.read_bytes().split(b"\0")[:-1]))
            note.unlink()
    return found


READER_COMMANDS = [
    "git diff HEAD",
    "git log --format='%h %s' -n 3",
    "grep -rn 'rm -rf' pkg",
    'grep "foo|bar" pkg/calc.py',
    "grep 'a;b' pkg && ls pkg",
    "cat pkg/calc.py 2>/dev/null | head -5",
    "cat pkg/calc.py > /dev/null",
    "ls a~b 'x~' \"q'uote\"",
    "ls 'it'\"'\"'s'",
    "echo a=b c:d e,f @g %h ^i +j",
    "git diff HEAD 2>&1 | tail -3; git status",
    "ls -la || echo none",
    "cd pkg && ls",
    "uv run pytest --collect-only -q tests/test_calc.py::test_add",
    "sort -t: -k2,2 pkg/calc.py",
    'ls "a b" pkg',
    "'ls' pkg",
    "find pkg -name '*.py'",
    "wc -l pkg/calc.py",
]


@pytest.mark.parametrize("command", READER_COMMANDS)
def test_a_reviewers_command_gives_each_program_the_words_the_guard_judged(
    repo: Repo, tmp_path: Path, command: str
) -> None:
    judged = [tuple(said) for said in plain_commands(command)]
    assert decision(repo.bash(command, "code-reviewer")) is None, command
    assert len(judged) == len(set(judged)), "a case runs each command once"
    assert bash_words(tmp_path, command) == set(judged), command


@pytest.mark.parametrize(
    ("command", "runs"),
    [
        ("ls=1 cat pkg/calc.py", {("cat", "pkg/calc.py")}),  # an assignment, then cat
        ('diff""3 a b', {("diff3", "a", "b")}),
        ("'git log' -n 1", set()),  # a program called `git log`, which there isn't
        ("git 'log -n' 1", {("git", "log -n", "1")}),  # a git subcommand called `log -n`
    ],
)
def test_a_command_that_runs_no_listed_program_is_refused(
    repo: Repo, tmp_path: Path, command: str, runs: set[tuple[str, ...]]
) -> None:
    """The fourth round of the phase 0 gate (7a): the list matched the start of the text, not the words."""
    assert bash_words(tmp_path, command) == runs
    assert decision(repo.bash(command, "code-reviewer")) == "deny"


COMMITS = [
    "git commit -m 'feat(calc): add numbers [P1-01]'",
    'git commit -m "it\'s \\"quoted\\", \\$5 and a \\\\ [P1-01]"',
    "git commit -m 'x [P1-01]' \\\n  -m 'body'",
    'git commit -m "$(cat <<\'EOF\'\nx [P1-01]\n\nround #3: "a && b", 1) `just check`, $HOME and a \\\nEOF\n)"',
    "git commit -m \"$(cat <<'EOF'\nx [P1-01]\nEOFs and EOF-like lines\nEOF\n)\" -m 'second'",
    "git commit --trailer -a -m 'x [P1-01]'",
    "git commit -m 'x [P1-01]' 2>&1",
    "git commit -m 'x [P1-01]' > /dev/null",
    "git commit -sm 'x [P1-01]'",
    "git commit -m 'a [P1-01]' -m \"b\nc\"",
]


@pytest.mark.parametrize("command", COMMITS)
def test_a_commit_gives_git_the_words_the_guard_and_the_gate_read(tmp_path: Path, command: str) -> None:
    said = commit_form(command)
    assert said is not None, command
    assert bash_words(tmp_path, command, ("git",)) == {tuple(said)}, command


@pytest.mark.parametrize(
    "command",
    [
        # The fourth round of the phase 0 gate: a backslash at a message line's end hid the delimiter line (18)
        "git commit -m \"$(cat <<'EOF'\nx [P1-01]\nbody \\\nEOF\n)\" -n -m \"$(cat <<'EOF'\nEOF\n)\"",
        # ... and bash 5.2 ends a heredoc in $(...) at a line such as `EOF)`, where the rest of the line goes on
        "git commit -m \"$(cat <<'EOF'\nx [P1-01]\nEOF)\" -n -m \"$(cat <<'EOF'\nEOF\n)\"",
    ],
)
def test_a_commit_that_gives_git_another_option_is_refused(repo: Repo, tmp_path: Path, command: str) -> None:
    got = bash_words(tmp_path, command, ("git",))
    if command.count("EOF)") and not any("-n" in words for words in got):
        pytest.skip("this bash doesn't end a heredoc at `EOF)`")
    assert any("-n" in words for words in got), got
    said = commit_form(command)
    assert said is None or "-n" in said
    assert decision(repo.bash(command)) == "deny"
    assert decision(repo.gate(command)) == "deny"
