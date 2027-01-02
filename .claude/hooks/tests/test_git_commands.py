"""bash_guard and the commit gate read a command as the shell would run it: git's own words, line continuations
joined, and redirections found wherever they stand.

The commit gate runs only for a command that Claude Code sees as `git commit` (its `if` in settings.json), so a
commit has to look like one: bash_guard refuses every other way to make one. The gate also looks at the
repository before the command runs, so a commit must be the whole command: anything else in it, such as a
`git add` inside `sh -c`, could change what the commit takes after the gate looked.
"""

from __future__ import annotations

import pytest
from conftest import Repo, decision, git, reason

MESSAGE = "'feat(calc): add numbers [P1-01]'"

REFUSED = {
    # A commit the gate's `if` might not see
    "commit-on-a-continued-line": "git \\\n    commit -m 'x [P1-01]'",
    "variable-split-from-git": "GIT_AUTHOR_NAME=x \\\ngit commit -m 'x [P1-01]'",
    "git-option-before-commit": "git -c user.name=Test commit -m 'x [P1-01]'",
    "work-tree-before-commit": "git -C . commit -m 'x [P1-01]'",
    "full-path-to-git": "/usr/bin/git commit -m 'x [P1-01]'",
    "after-a-wrapper": "time git commit -m 'x [P1-01]'",
    "after-env": "env GIT_AUTHOR_NAME=x git commit -m 'x [P1-01]'",
    "in-a-subshell": "(git commit -m 'x [P1-01]')",
    "in-a-group": "{ git commit -m 'x [P1-01]'; }",
    "in-a-command-substitution": "echo \"$(git commit -m 'x [P1-01]')\"",
    "in-backquotes": "echo `git commit -m 'x [P1-01]'`",
    "in-a-shell-heredoc": "bash <<'EOF'\ngit commit -m 'x [P1-01]'\nEOF",
    "in-python-code": "python3 - <<'EOF'\nimport subprocess\nsubprocess.run(['git', 'commit', '-m', 'x'])\nEOF",
    "through-an-alias-on-the-command-line": "git -c alias.ci=commit ci -m 'x [P1-01]'",
    # Anything else in the command runs after the gate looked at the repository
    "stage-then-commit": "git add -A && git commit -m 'x [P1-01]'",
    "an-add-inside-sh-c": "sh -c 'git add -A' && git commit -m 'x [P1-01]'",
    "an-add-through-xargs": "echo -A | xargs git add && git commit -m 'x [P1-01]'",
    # The gate's diff still has the file; the commit would delete it
    "a-file-taken-out-of-the-index-first": "git rm --cached pkg/calc.py; git commit -m 'x [P1-01]'",
    "a-stash-first": "git stash && git commit -m 'x [P1-01]'",
    "an-add-through-a-shell-alias": "alias ga='git add -A'; ga; git commit -m 'x [P1-01]'",
    "an-add-in-a-shell-function": "stage() { git add -A; }; stage && git commit -m 'x [P1-01]'",
    "an-add-in-the-background": "git add -A & git commit -m 'x [P1-01]'",
    "a-command-after-the-commit": "git commit -m 'x [P1-01]' && git log -1",
    "log-n-on-the-next-line": "git commit -m 'x [P1-01]'\ngit log -n 5",
    "piped": "git commit -m 'x [P1-01]' | tail -5",
    "a-variable-before-git": "GIT_AUTHOR_NAME=x git commit -m 'x [P1-01]'",
    "another-index": "GIT_INDEX_FILE=/tmp/index git commit -m 'x [P1-01]'",
    "a-redirection-into-a-tracked-file": "git commit -am 'x [P1-01]' > pkg/calc.py",
    # -n and --amend where a pattern couldn't see them
    "n-after-a-redirect-that-overwrites": "git commit -m 'x [P1-01]' >|/tmp/out.txt -n",
    "n-after-a-redirect-of-both-outputs": "git commit -m 'x [P1-01]' &>/tmp/out.txt -n",
    "amend-shortened": "git commit --am -m 'x [P1-01]'",
    "amend-shortened-less": "git commit --amen -m 'x [P1-01]'",
    # Commands that make or rewrite commits without the pre-commit hook (policy.toml git_refused)
    "cherry-pick": "git cherry-pick abc1234",
    "revert": "git revert --no-edit HEAD",
    "am": "git am < /tmp/patches.mbox",
    "commit-tree": "git commit-tree HEAD^{tree} -p HEAD -m x",
    "rebase": "git rebase main",
    # A two-word rule split by a line continuation
    "git-apply-on-a-continued-line": "git \\\napply /tmp/change.patch",
    # Redirections that write a protected file
    "overwrite-a-task-file": "echo x >| docs/progress/tasks/P1-01.md",
    "both-outputs-to-a-task-file": "echo x &> docs/progress/tasks/P1-01.md",
    "errors-to-a-task-file": "echo x 2> docs/progress/tasks/P1-01.md",
    "append-to-pyproject-after-a-descriptor": "echo '[tool.pytest]' 1>> pyproject.toml",
    "both-outputs-to-a-file": "echo x >&pyproject.toml",
    "a-redirection-in-a-substitution": 'echo "$(echo x > docs/progress/tasks/P1-01.md)"',
    # The phase 0 gate: a commit of chosen paths or chosen hunks holds other content than the diff that was verified
    "a-path-after-the-message": "git commit -m 'x [P1-01]' pkg/calc.py",
    "paths-after-a-double-dash": "git commit -m 'x [P1-01]' -- pkg/calc.py",
    "only": "git commit -o -m 'x [P1-01]' pkg/calc.py",
    "only-spelled-out": "git commit --only -m 'x [P1-01]'",
    "include": "git commit -i -m 'x [P1-01]' pkg/calc.py",
    "patch": "git commit -p -m 'x [P1-01]'",
    "patch-in-a-group": "git commit -apm 'x [P1-01]'",
    "interactive": "git commit --interactive -m 'x [P1-01]'",
    "a-pathspec-file": "git commit --pathspec-from-file=/tmp/paths -m 'x [P1-01]'",
    # ... and a subject the gate never read
    "fixup": "git commit --fixup=HEAD -m 'x [P1-01]'",
    "squash-shortened": "git commit --squ HEAD -m 'x [P1-01]'",
    # A substitution runs before the commit, after the gate looked
    "a-substitution-in-the-message": 'git commit -m "x $(git add -A) [P1-01]"',
    "backquotes-in-the-message": 'git commit -m "x `git add -A` [P1-01]"',
    "an-open-heredoc-in-the-message": 'git commit -m "$(cat <<EOF\nx $(git add -A) [P1-01]\nEOF\n)"',
    # The third round of the phase 0 gate: an unquoted $(cat <<'EOF' ...) hid what it prints from the guard and the gate
    "n-from-an-unquoted-heredoc": "git commit -m 'x [P1-01]' $(cat <<'EOF'\n-n\nEOF\n)",
    "a-path-from-an-unquoted-heredoc": "git commit -m 'x [P1-01]' $(cat <<'EOF'\npkg/calc.py\nEOF\n)",
    # The fourth round: the gate's hook runs only on `git commit` as written (its `if`), so these ran without the
    # gate (25); a backslash at a message line's end hid the delimiter from the guard, where bash ends the message
    # and git gets the -n after it (18); and bash 5.2 ends it at `EOF)` too
    "git-through-a-variable": "g=git; $g commit -m 'x [P1-01]'",
    "git-in-quotes": "'git' commit -m 'x [P1-01]'",
    "commit-in-quotes": "git 'commit' -m 'x [P1-01]'",
    "commit-in-double-quotes": "git \"commit\" -m 'x [P1-01]'",
    "two-spaces": "git  commit -m 'x [P1-01]'",
    "a-tab": "git\tcommit -m 'x [P1-01]'",
    "a-backslash-before-the-delimiter-line": (
        "git commit -m \"$(cat <<'EOF'\nx [P1-01]\nbody \\\nEOF\n)\" -n -m \"$(cat <<'EOF'\nEOF\n)\""
    ),
    "an-early-delimiter-line": "git commit -m \"$(cat <<'EOF'\nx [P1-01]\nEOF)\" -n -m \"$(cat <<'EOF'\nEOF\n)\"",
    # The fifth round: git reads a negated or shortened option otherwise than the gate did (24), so a commit takes
    # only the options it lists; a program the guard can't name never reaches the gate (25); and a `~` becomes a
    # folder's path, so git gets other words than the guard read (31)
    "a-negated-message": "git commit -m 'x [P1-01]' --no-message -m wip",
    "a-negated-all": "git commit -a --no-all -m 'x [P1-01]'",
    "a-cleanup-mode": "git commit --cleanup=scissors -m 'x [P1-01]'",
    "a-shortened-message-option": "git commit --mess 'x [P1-01]'",
    "a-group-with-an-unlisted-option": "git commit -uno -m 'x [P1-01]'",
    "git-from-a-substitution": "GIT=$(command -v git); $GIT commit -m 'x [P1-01]'",
    "git-in-backquotes": "`command -v git` commit -m 'x [P1-01]'",
    "a-tilde-bash-would-expand": "git commit --author ~ -m 'x [P1-01]'",
    # ... and a line continuation inside a word, which bash takes out (`--amen` is --amend), a redirection target that
    # goes on into a quote, a tab after commit and a newline before git, for which the gate's hook may not run
    "a-continued-amend": "git commit -m 'x [P1-01]' --a\\\nmen",
    "a-trailer-continued-into-its-value": "git commit -m 'x [P1-01]' --trailer\\\n-n",
    "a-redirection-target-that-goes-on": "git commit -m 'x [P1-01]' > /tmp/x'-a'",
    "a-tab-after-commit": "git commit\t-m 'x [P1-01]'",
    "a-newline-before-git": "\ngit commit -m 'x [P1-01]'",
    # The sixth round: a program the guard can't name behind git's own options, in a function, after a redirection,
    # `time -p` or a case pattern (25); and a carriage return or a no-break space at the end, which stays with the
    # message or becomes a path (36)
    "a-substitution-as-gits-folder": "git -C $(git rev-parse --show-toplevel) commit -n -m 'x [P1-01]'",
    "a-substitution-in-a-setting": "git -c user.name=$(whoami) commit -m 'x [P1-01]'",
    "a-substitution-in-gits-dir": "git --git-dir=$(pwd)/.git commit -m 'x [P1-01]'",
    "a-force-push-after-a-substitution": "git -C $(git rev-parse --show-toplevel) push --force origin task/P1-01",
    "a-hard-reset-after-a-substitution": "git -C $(git rev-parse --show-toplevel) reset --hard",
    "a-force-push-after-a-substitution-in-a-setting": "git -c user.name=$(whoami) push --force origin task/P1-01",
    "a-force-push-with-a-substitution-glued-on": "git push$(echo) --force origin task/P1-01",
    "a-commit-with-a-substitution-glued-on": "git commit$(echo) -n -m 'x [P1-01]'",
    "git-from-a-default-value": "${GIT:-/usr/bin/git} commit -m 'x [P1-01]'",
    "git-by-a-variable-in-a-function": "g() { $GIT commit -m 'x [P1-01]'; }; g",
    "git-by-a-variable-in-a-function-with-a-space": "g () { $GIT commit -m 'x [P1-01]'; }; g",
    "git-by-a-variable-after-a-redirection": ">/dev/null $GIT commit -m 'x [P1-01]'",
    "git-by-a-variable-after-time-and-its-option": "time -p $GIT commit -m 'x [P1-01]'",
    "git-by-a-variable-after-a-case-pattern": "case x in x) $GIT commit -m 'x [P1-01]';; esac",
    "git-by-a-variable-after-a-pattern-on-its-own-line": "case x in\n  x) $GIT commit -m 'x [P1-01]';;\nesac",
    "a-carriage-return-at-the-end": "git commit -m 'x [P1-01]'\r",
    "a-no-break-space-at-the-end": "git commit -m 'x [P1-01]'\u00a0",
    # The seventh round: a redirection between git and its subcommand (25); git-commit by its path (50); nested quotes
    # in a folder; and a word the guard can't read where a program stands before commit (44, 45). A commit hidden any
    # other way, as through a wrapper such as env, `c=commit; git $c`, xargs, an alias or `git "$@"` in a function, is
    # a minor since the person's choices after the seventh and eighth rounds (ADR 0028)
    "a-redirection-before-the-subcommand": "git 2>/dev/null commit -n -m 'x [P1-01]'",
    "a-redirection-before-a-force-push": "git 2>/dev/null push --force origin task/P1-01",
    "two-redirections-before-a-hard-reset": "git 2>&1 >/dev/null reset --hard",
    "git-commit-from-gits-exec-path": "$(git --exec-path)/git-commit -n -m 'x [P1-01]'",
    "git-commit-by-its-path": "/usr/lib/git-core/git-commit -n -m 'x [P1-01]'",
    "a-folder-with-nested-quotes": 'git -C "$(dirname "/tmp/a b")" commit -n -m \'x [P1-01]\'',
    "git-by-a-variable-in-two-subshells": "(($GIT commit -n -m 'x [P1-01]'); true)",
    "git-by-a-variable-after-a-quoted-parenthesis": "x='(a' $GIT commit -n -m 'x [P1-01]'",
    "git-by-a-variable-before-its-options": "$GIT -C . commit -n -m 'x [P1-01]'",
    "gits-options-by-a-variable": "git $opts commit -m 'x [P1-01]'",
    # The eighth round: a default value with a space (60), git-commit after an assignment or `then`, backquotes in a
    # folder's double quotes, nohup, and a hook's setting before a subcommand from a substitution (61)
    "git-from-a-default-with-a-space": "${GIT:-env git} commit -n -m 'x [P1-01]'",
    "git-commit-after-an-assignment": "X=1 /usr/lib/git-core/git-commit -n -m 'x [P1-01]'",
    "git-commit-after-then": "if true; then /usr/lib/git-core/git-commit -n -m 'x [P1-01]'; fi",
    "a-folder-with-backquotes-in-quotes": 'git -C "`dirname "/tmp/a b"`" commit -n -m \'x [P1-01]\'',
    "git-by-a-variable-after-nohup": "nohup $GIT commit -n -m 'x [P1-01]'",
    "git-by-a-variable-in-a-function-with-its-keyword": "function g() { $GIT commit -n -m 'x [P1-01]'; }; g",
    "git-by-a-variable-in-a-function-with-its-keyword-and-a-space": "function g () { $GIT commit -n; }; g",
    # two subshells in backquotes, which only `$((` could make arithmetic (found while fixing the eighth round)
    "git-by-a-variable-in-two-subshells-in-backquotes": "echo `(($GIT commit -n -m 'x [P1-01]'); true)`",
    "git-by-a-variable-in-two-subshells-in-quoted-backquotes": 'echo "`(($GIT commit -n); true)`"',
    "a-hooks-setting-before-a-hidden-subcommand": "git -c hook.prek-managed-pre-commit.enabled=false $(echo merge) x",
}

ALLOWED = {
    "the-commit-alone": "git commit -m 'x [P1-01]'",
    "errors-copied-to-the-output": "git commit -m 'x [P1-01]' 2>&1",
    "stage-by-name": "git add pkg/calc.py tests/test_calc.py",
    "log-grep-commit": "git log --grep commit -n 5",
    "a-note-that-names-commit": "echo 'git hooks run before each commit' >> /tmp/notes.md",
    "a-message-that-names-n": "git commit -m 'refuse git commit -n [P1-01]'",
    "a-hash-in-the-message": "git commit -m 'fix#1 [P1-01]'",
    "a-redirect-that-overwrites": "git commit -m 'x [P1-01]' >|/tmp/out.txt",
    "a-body-on-a-continued-line": "git commit -m 'x [P1-01]' \\\n  -m 'body'",
    "a-variable-before-another-git-command": "GIT_AUTHOR_NAME=x git log -1",
    "a-git-option-before-log": "git -c core.quotepath=false log -1",
    "git-help": "git help commit",
    "python-that-reads-the-log": (
        "python3 - <<'EOF'\nimport subprocess\n"
        "log = subprocess.run(['git', 'log', '--format=%H'], capture_output=True, text=True).stdout\n"
        "for commit in log.split():\n    print(commit)\nEOF"
    ),
    "errors-copied-to-output": "uv run pytest tests -q 2>&1 | tail -5",
    "errors-to-a-scratch-file": "uv run pytest tests -q 2> /tmp/errors.txt",
    "a-greater-than-sign-in-quotes": "echo 'a > docs/progress/tasks/P1-01.md'",
    "an-author-and-its-value": "git commit --author 'A B <a@example.com>' -m 'x [P1-01]'",
    "a-trailer": "git commit -m 'x [P1-01]' --trailer 'Reviewed-by: A <a@example.com>'",
    "signed-off": "git commit -s -m 'x [P1-01]'",
    "a-dollar-in-single-quotes": "git commit -m 'costs $(5) [P1-01]'",
    "a-quoted-heredoc-in-the-message": "git commit -m \"$(cat <<'EOF'\nx [P1-01]\n\nbody\nEOF\n)\"",
    "a-heredoc-message-with-backquotes": "git commit -m \"$(cat <<'EOF'\nx [P1-01]\n\n1) `just check` ran\nEOF\n)\"",
    "a-quote-made-of-three": "git commit -m 'it'\"'\"'s [P1-01]'",
    # The fourth round: a hash or `&&` in a heredoc message is text, and an option's value is no option
    "a-hash-and-ands-in-a-heredoc-message": (
        'git commit -m "$(cat <<\'EOF\'\nx [P1-01]\n\nround #3: "a && b" and it\'s done\nEOF\n)"'
    ),
    "a-trailer-whose-value-looks-like-an-option": "git commit --trailer -a -m 'x [P1-01]'",
    # The fifth round: the options a commit may take, alone, spelled out or in a group
    "quiet-and-signed-off-in-a-group": "git commit -sqm 'x [P1-01]'",
    "message-and-all-spelled-out": "git commit --message='x [P1-01]' --all --signoff --quiet",
    "git-with-a-variable-in-its-words": 'for f in pkg/calc.py tests/test_calc.py; do git add "$f"; done',
    "a-heredoc-message-that-shows-a-heredoc": (
        "git commit -m \"$(cat <<'EOF'\nx [P1-01]\n\nWrite it with `cat <<EOF`.\nEOF\n)\""
    ),
    "a-heredoc-message-whose-last-line-ends-in-a-backslash": (
        "git commit -m \"$(cat <<'EOF'\nx [P1-01]\n\nends in a backslash \\\nEOF\n)\""
    ),
    # The sixth round: commands that the checks for a hidden program refused (37, 38), and words inside a short option
    # that name no credential file (39)
    "a-substitution-as-gits-folder-outside-a-commit": "git -C $(git rev-parse --show-toplevel) status --short",
    "a-message-that-names-xargs-and-git": "git commit -m 'fix(kit): stop xargs from hiding git [P1-01]'",
    "a-message-joined-to-a-group-that-names-secrets": "git commit -am'fix(secrets): mask them [P1-01]'",
    "a-message-joined-to-its-option-that-starts-with-secrets": "git commit -m'secrets: mask them [P1-01]'",
    "a-message-that-starts-with-secrets": "git commit -m 'secrets: mask them [P1-01]'",
    # an option that git doesn't have ends git's own options, so the variable after it is no hidden subcommand
    "a-variable-after-an-option-git-lacks": 'git --paginate-all "$x" commit',
    "a-search-of-the-log-for-secrets": "git log -Ssecrets -- packages",
    "xargs-that-runs-grep-for-git": "git ls-files | xargs grep -l git",
    "xargs-that-stages-the-changed-files": "git diff --name-only | xargs git add",
    "a-commit-continued-between-its-words": "git commit -m 'x [P1-01]' \\\n  -a \\\n  -m 'body'",
    "a-continuation-at-a-words-end": "git commit -m 'x [P1-01]'\\\n  -m 'body'",
    # The seventh round: the project's folder as git's -C (49), and a page about git-commit
    "the-projects-folder-before-a-new-branch": "git -C $(git rev-parse --show-toplevel) checkout -b task/P1-02",
    "the-projects-folder-before-unstaging": "git -C $(git rev-parse --show-toplevel) restore --staged pkg/calc.py",
    "the-projects-folder-quoted": 'git -C "$(git rev-parse --show-toplevel)" restore --staged pkg/calc.py',
    # after a cd, the project's folder is still the root, so this is the root's blueprint, no protected folder
    "the-projects-folder-after-a-cd": "cd docs && git -C $(git rev-parse --show-toplevel) checkout -- blueprint",
    "a-manual-page": "man git-commit",
}


@pytest.mark.parametrize("command", REFUSED.values(), ids=list(REFUSED))
def test_refused(repo: Repo, command: str) -> None:
    assert decision(repo.bash(command)) == "deny", command


@pytest.mark.parametrize("command", ALLOWED.values(), ids=list(ALLOWED))
def test_allowed(repo: Repo, command: str) -> None:
    assert decision(repo.bash(command)) is None, command


def test_the_gate_reads_a_commit_only_in_its_one_form(repo: Repo) -> None:
    """ADR 0028: the gate reads the commit with the guard's function, so a form the guard would refuse is refused here
    too, whatever reaches the gate."""
    out = repo.gate("git commit -m 'x [P1-01]' $(cat <<'EOF'\n-n\nEOF\n)")
    assert decision(out) == "deny"
    assert "one form the guard and the gate read for certain" in out["hookSpecificOutput"]["permissionDecisionReason"]


def test_a_commit_through_an_alias_in_gits_config_is_refused(repo: Repo) -> None:
    git(repo.root, "config", "alias.ci", "commit")
    git(repo.root, "config", "alias.save", "!git commit -m wip")
    assert decision(repo.bash("git ci -m 'x [P1-01]'")) == "deny"
    assert decision(repo.bash("git save")) == "deny"
    assert decision(repo.bash("git -c alias.lg=log lg -1")) is None


def _staged_change(repo: Repo) -> None:
    """A change the gate would refuse: the plan isn't approved and nothing was verified."""
    repo.write("pkg/calc.py", "def add(a, b):\n    return a + b\n")
    git(repo.root, "add", "-A")


def test_the_gate_sees_a_commit_split_over_lines(repo: Repo) -> None:
    _staged_change(repo)
    assert decision(repo.gate(f"git commit -m {MESSAGE}")) == "deny"
    assert decision(repo.gate(f"git \\\n    commit -m {MESSAGE}")) == "deny"


def test_the_gate_sees_a_commit_through_an_alias(repo: Repo) -> None:
    _staged_change(repo)
    git(repo.root, "config", "alias.ci", "commit")
    assert decision(repo.gate(f"git ci -m {MESSAGE}")) == "deny"


def test_the_gate_ignores_commands_that_only_name_a_commit(repo: Repo) -> None:
    _staged_change(repo)
    for command in ("echo 'git hooks run before each commit' >> /tmp/notes.md", "git log --grep commit -n 5"):
        assert decision(repo.gate(command)) is None, command


def test_the_gate_reads_a_message_in_a_group_of_options(ready: Repo) -> None:
    """-am stages the tracked changes and takes the message: the gate reads it as the subject."""
    assert decision(ready.gate(f"git commit -am {MESSAGE}")) is None
    assert decision(ready.gate(f"git commit -sqm {MESSAGE}")) is None
    assert decision(ready.gate(f"git commit -anm {MESSAGE}")) == "deny"
    assert decision(ready.gate(f"git commit -uno -m {MESSAGE}")) == "deny"  # not listed (the fifth round)


def test_the_gate_refuses_a_commit_of_chosen_paths(ready: Repo) -> None:
    """The phase 0 gate: `git commit -m ... <path>` commits that file as it is in the working tree, not the staged diff
    that `just verify` and the reviews saw. The gate reads git's arguments for itself too."""
    for command in (f"git commit -m {MESSAGE} pkg/calc.py", f"git commit -o -m {MESSAGE}", f"git commit -pm {MESSAGE}"):
        out = ready.gate(command)
        assert decision(out) == "deny", command
        assert "Commit what is staged" in out["hookSpecificOutput"]["permissionDecisionReason"], command
    assert decision(ready.gate(f"git commit -m {MESSAGE}")) is None


def test_the_gate_reads_a_commit_only_as_written(ready: Repo) -> None:
    """The fourth round of the phase 0 gate: the gate's hook runs only on `git commit` as written, so the guard
    refuses every other spelling, and the gate refuses one that reaches it anyway."""
    for command in (f"git  commit -m {MESSAGE}", f"git \\\n  commit -m {MESSAGE}", f"git 'commit' -m {MESSAGE}"):
        out = ready.gate(command)
        assert decision(out) == "deny", command
        assert "as it is at the start of the command" in out["hookSpecificOutput"]["permissionDecisionReason"], command
    assert decision(ready.gate(f"git commit -m {MESSAGE}")) is None


def test_the_gate_reads_a_redirection_as_no_path(ready: Repo) -> None:
    """The second round of the phase 0 gate: since PR #29 the gate took `2>&1` for a path and refused the commit,
    though bash_guard lets it through and git never sees it."""
    for command in (f"git commit -m {MESSAGE} 2>&1", f"git commit -m {MESSAGE} > /tmp/commit.log"):
        assert decision(ready.gate(command)) is None, command


@pytest.mark.parametrize(
    ("command", "why"),
    [
        # The eighth round of the phase 0 gate: the new refusals are refused for their own reason, not another's
        ("git 2>/dev/null commit -n -m 'x [P1-01]'", "as a Bash command of its own"),
        ("$(git --exec-path)/git-commit -n -m 'x [P1-01]'", "as a Bash command of its own"),
        ("X=1 /usr/lib/git-core/git-commit -n -m 'x [P1-01]'", "as a Bash command of its own"),
        ("${GIT:-env git} commit -n -m 'x [P1-01]'", "Run git by its name"),
        ("case x in\n  x) $GIT commit -m 'x [P1-01]';;\nesac", "Run git by its name"),
        ("git $opts commit -m 'x [P1-01]'", "Run git by its name"),
        ("git 2>/dev/null push --force origin task/P1-01", "No force push"),
        ("git -c hook.prek-managed-pre-commit.enabled=false $(echo merge) x", "git hook"),
    ],
)
def test_refused_for_its_reason(repo: Repo, command: str, why: str) -> None:
    out = repo.bash(command)
    assert decision(out) == "deny", command
    assert why in reason(out), reason(out)
