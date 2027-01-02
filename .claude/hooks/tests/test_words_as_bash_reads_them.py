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
    "uv run pytest --collect-only -q tests/test_calc.py::test_add",
    "sort -t: -k2,2 pkg/calc.py",
    'ls "a b" pkg',
    "'ls' pkg",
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
        ("find pkg -name x -rm", {("find", "pkg", "-name", "x", "-rm")}),  # not listed since the fifth round (7a)
        ("cd pkg && ls", {("cd", "pkg"), ("ls",)}),  # not listed since the seventh round (47)
    ],
)
def test_a_command_that_runs_no_listed_program_is_refused(
    repo: Repo, tmp_path: Path, command: str, runs: set[tuple[str, ...]]
) -> None:
    """The fourth round of the phase 0 gate (7a): the list matched the start of the text, not the words."""
    assert bash_words(tmp_path, command) == runs
    assert decision(repo.bash(command, "code-reviewer")) == "deny"


# The subject the ready task accepts, so that a refusal below comes from the form (the fifth round of the phase 0
# gate found a test whose subject the gate refused whatever the options were)
SUBJECT = "feat(calc): add numbers [P1-01]"
COMMITS = [
    f"git commit -m '{SUBJECT}'",
    f'git commit -m "{SUBJECT}" -m "it\'s \\"quoted\\", \\$5 and a \\\\"',
    f"git commit -m '{SUBJECT}' \\\n  -m 'body'",
    f'git commit -m "$(cat <<\'EOF\'\n{SUBJECT}\n\nround #3: "a && b", 1) `just check`, $HOME and a \\\nEOF\n)"',
    f"git commit -m \"$(cat <<'EOF'\n{SUBJECT}\n\nEOFs, `cat <<EOF` and EOF-like lines\nEOF\n)\" -m 'second'",
    f"git commit --trailer -a -m '{SUBJECT}'",
    f"git commit -m '{SUBJECT}' 2>&1",
    f"git commit -m '{SUBJECT}' > /dev/null",
    f"git commit -sm '{SUBJECT}'",
    f"git commit -sqm '{SUBJECT}'",
    f"git commit --message='{SUBJECT}' --all --signoff --quiet",
    f"git commit -m '{SUBJECT}' -m \"b\nc\"",
    # A line continuation at a word's end, before a blank, ends the word, as bash reads it
    f"git commit -m '{SUBJECT}'\\\n  -m 'body'",
]


@pytest.mark.parametrize("command", COMMITS)
def test_a_commit_gives_git_the_words_the_guard_and_the_gate_read(ready: Repo, tmp_path: Path, command: str) -> None:
    """Each commit form gives git the words both hooks read from the raw command, and both let it through for a task
    that is ready to commit."""
    said = commit_form(command)
    assert said is not None, command
    assert bash_words(tmp_path, command, ("git",)) == {tuple(said)}, command
    assert decision(ready.bash(command)) is None, command
    assert decision(ready.gate(command)) is None, command


@pytest.mark.parametrize(
    "command",
    [
        # The fourth round of the phase 0 gate: a backslash at a message line's end hid the delimiter line (18)
        f"git commit -m \"$(cat <<'EOF'\n{SUBJECT}\nbody \\\nEOF\n)\" -n -m \"$(cat <<'EOF'\nEOF\n)\"",
        # ... and bash 5.2 ends a heredoc in $(...) at a line such as `EOF)`, where the rest of the line goes on
        f"git commit -m \"$(cat <<'EOF'\n{SUBJECT}\nEOF)\" -n -m \"$(cat <<'EOF'\nEOF\n)\"",
        # ... and the fifth: a line continuation inside a word, which bash takes out, so this is --no-verify
        f"git commit -m '{SUBJECT}' --no-ve\\\nrify",
    ],
)
def test_a_commit_that_gives_git_another_option_is_refused(ready: Repo, tmp_path: Path, command: str) -> None:
    got = bash_words(tmp_path, command, ("git",))
    if "EOF)" in command and not any("-n" in words for words in got):
        pytest.skip("this bash doesn't end a heredoc at `EOF)`")
    assert any({"-n", "--no-verify"} & set(words) for words in got), got
    assert decision(ready.bash(command)) == "deny"
    assert decision(ready.gate(command)) == "deny"


@pytest.mark.parametrize(
    ("command", "bash_gives"),
    [
        # The seventh round of the phase 0 gate (53): bash turns a `~` after `=` or `:` in a word into the home
        # folder's path, so git gets other words than the hooks read, with no line continuation to refuse first
        (f"git commit -m '{SUBJECT}' -m x=~", "x={home}"),
        (f"git commit -m '{SUBJECT}' --trailer x=a:~", "x=a:{home}"),
    ],
)
def test_a_tilde_that_bash_turns_into_a_folder_is_refused(
    ready: Repo, tmp_path: Path, command: str, bash_gives: str
) -> None:
    (got,) = bash_words(tmp_path, command, ("git",))
    assert bash_gives.format(home=tmp_path) in got, got
    assert commit_form(command) is None
    assert decision(ready.bash(command)) == "deny"
    assert decision(ready.gate(command)) == "deny"


@pytest.mark.parametrize(
    ("command", "bash_gives"),
    [
        # The sixth round of the phase 0 gate: a line continuation inside a word goes on with the word, so this is
        # --author, and the person chose to refuse it in a commit (ADR 0028) ...
        (f"git commit -m '{SUBJECT}' --a\\\nuthor 'A B <a@example.com>'", "--author"),
        # ... also right after a redirection's target, whose file is then `out-a`, so git gets no -a (33) ...
        (f"git commit -m '{SUBJECT}' > out\\\n-a", None),
        # ... and before a `~`, which bash then turns into the home folder's path (34)
        (f"git commit -m '{SUBJECT}' -m x=\\\n~", "x={home}"),
        (f"git commit -m '{SUBJECT}' --trailer x=a:\\\n~", "x=a:{home}"),
    ],
)
def test_a_line_continuation_inside_a_commits_word_is_refused(
    ready: Repo, tmp_path: Path, command: str, bash_gives: str | None
) -> None:
    (got,) = bash_words(tmp_path, command, ("git",))
    if bash_gives is None:
        assert "-a" not in got, got
    else:
        assert bash_gives.format(home=tmp_path) in got, got
    assert commit_form(command) is None
    assert decision(ready.bash(command)) == "deny"
    assert decision(ready.gate(command)) == "deny"
