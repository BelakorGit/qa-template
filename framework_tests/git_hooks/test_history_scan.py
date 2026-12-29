"""P0-12: `tools/gitleaks.py history` scans every commit, CI's backstop for the pre-commit hook (section 7, ADR 0027).

git runs no pre-commit hook for some commands, and a person can skip it. Each test scans a throwaway repository that
holds a copy of the script, so the tests need no network, only the Gitleaks that `just setup` installs.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "tools" / "gitleaks.py"
INSTALL = Path.home() / ".local/share/gitleaks/8.30.1"

# A made-up AWS access key, joined from parts so that no scanner flags this file.
PLANTED = "".join(("AK", "IA", "Q7MZ", "3NXR", "5TBK", "2WPL"))
KEY_LINE = f"aws_access_key_id = {PLANTED}\n"
CLEAN_LINE = "region = eu-west-1\n"
ALLOW_ALL = "[extend]\nuseDefault = true\n\n[[allowlists]]\npaths = ['''.*''']\n"


def _env() -> dict[str, str]:
    """An environment with nothing inherited that changes what git and Gitleaks read."""
    dropped = ("GIT_", "GITLEAKS_", "JUST_")
    env = {k: v for k, v in os.environ.items() if not k.startswith(dropped) and k != "XDG_CONFIG_HOME"}
    env.update(
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
        GIT_AUTHOR_NAME="Test",
        GIT_AUTHOR_EMAIL="test@example.com",
        GIT_COMMITTER_NAME="Test",
        GIT_COMMITTER_EMAIL="test@example.com",
    )
    return env


def _run(args: list[str], cwd: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args, cwd=cwd, env=env, capture_output=True, encoding="utf-8", errors="replace", check=False, timeout=300
    )


def _output(result: subprocess.CompletedProcess[str]) -> str:
    """Everything a command printed, without colour codes."""
    return re.sub(r"\x1b\[[0-9;]*m", "", result.stdout + result.stderr)


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


class Repo:
    """A repository with a copy of the script, which git doesn't track."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def add_script(self) -> None:
        (self.root / "tools").mkdir()
        shutil.copy2(SCRIPT, self.root / "tools" / SCRIPT.name)

    def git(self, *args: str, env: dict[str, str] | None = None) -> str:
        result = _run(["git", *args], self.root, {**_env(), **(env or {})})
        assert result.returncode == 0, f"git {' '.join(args)} failed:\n{_output(result)}"
        return result.stdout

    def commit(self, path: str, text: str) -> None:
        _write(self.root / path, text)
        self.git("add", "--", path)
        self.git("commit", "-qm", f"chore: {path}")

    def delete(self, path: str) -> None:
        self.git("rm", "-q", "--", path)
        self.git("commit", "-qm", f"chore: delete {path}")

    def scan(self, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        """Scan the history as CI does."""
        command = [sys.executable, "-I", "tools/gitleaks.py", "history"]
        return _run(command, self.root, {**_env(), **(env or {})})


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    """A repository with one clean commit."""
    assert INSTALL.is_dir(), f"Gitleaks isn't installed in {INSTALL}; run `just setup`"
    built = Repo(tmp_path / "repo")
    built.root.mkdir()
    built.git("init", "-q", "-b", "work")
    built.add_script()
    built.commit("notes.txt", "Notes.\n")
    return built


@dataclass
class Trick:
    """How the key got into the history, and what a scan would have to see through."""

    env: dict[str, str] = field(default_factory=dict)
    hides_from_log: bool = False


Arrange = Callable[[Repo, Path], Trick]


def _plain(repo: Repo, _tmp: Path) -> Trick:
    repo.commit("app.cfg", KEY_LINE)
    return Trick()


def _on_another_branch(repo: Repo, _tmp: Path) -> Trick:
    repo.git("switch", "-qc", "side")
    repo.commit("app.cfg", KEY_LINE)
    repo.git("switch", "-q", "work")
    return Trick()


def _added_by_a_merge_commit(repo: Repo, _tmp: Path) -> Trick:
    repo.git("switch", "-qc", "side")
    repo.commit("side.txt", "Side.\n")
    repo.git("switch", "-q", "work")
    repo.commit("work.txt", "Work.\n")
    repo.git("merge", "-q", "--no-ff", "--no-commit", "side")
    repo.commit("app.cfg", KEY_LINE)
    assert len(repo.git("rev-list", "--parents", "-n", "1", "HEAD").split()) == 3, "expected a merge commit"
    return Trick(hides_from_log=True)


def _hidden_by_gitattributes(repo: Repo, _tmp: Path) -> Trick:
    repo.commit(".gitattributes", "app.cfg -diff\n")
    repo.commit("app.cfg", KEY_LINE)
    return Trick(hides_from_log=True)


def _hidden_and_deleted_later(repo: Repo, tmp: Path) -> Trick:
    trick = _hidden_by_gitattributes(repo, tmp)
    repo.delete("app.cfg")
    return trick


def _global_config(tmp: Path, text: str) -> dict[str, str]:
    config = tmp / "gitconfig"
    _write(config, text)
    return {"GIT_CONFIG_GLOBAL": str(config)}


def _hidden_by_the_machines_attributes(repo: Repo, tmp: Path) -> Trick:
    attributes = tmp / "attributes"
    _write(attributes, "app.cfg -diff\n")
    repo.commit("app.cfg", KEY_LINE)
    return Trick(env=_global_config(tmp, f'[core]\nattributesFile = "{attributes.as_posix()}"\n'), hides_from_log=True)


def _hidden_by_a_text_converter(repo: Repo, tmp: Path) -> Trick:
    repo.commit(".gitattributes", "app.cfg diff=silent\n")
    repo.commit("app.cfg", KEY_LINE)
    # git runs the converter in its own shell, on every system; `true` prints nothing for the file.
    return Trick(env=_global_config(tmp, '[diff "silent"]\ntextconv = true\n'), hides_from_log=True)


def _ignored_by_tracked_gitleaks_files(repo: Repo, _tmp: Path) -> Trick:
    repo.commit("app.cfg", KEY_LINE)
    commit = repo.git("rev-parse", "HEAD").strip()
    repo.commit(".gitleaksignore", f"{commit}:app.cfg:aws-access-token:1\napp.cfg:aws-access-token:1\n")
    repo.commit(".gitleaks.toml", ALLOW_ALL)
    return Trick()


def _allow_comment(repo: Repo, _tmp: Path) -> Trick:
    repo.commit("app.cfg", KEY_LINE.rstrip("\n") + "  # gitleaks:allow\n")
    return Trick()


def _replaced_content(repo: Repo, tmp: Path) -> Trick:
    repo.commit("app.cfg", KEY_LINE)
    planted = repo.git("rev-parse", "HEAD:app.cfg").strip()
    _write(tmp / "clean.cfg", CLEAN_LINE)
    harmless = repo.git("hash-object", "-w", str(tmp / "clean.cfg")).strip()
    repo.git("replace", planted, harmless)
    return Trick(hides_from_log=True)


LEAKS: dict[str, Arrange] = {
    "plain": _plain,
    "on-another-branch": _on_another_branch,
    "added-by-a-merge-commit": _added_by_a_merge_commit,
    "hidden-by-gitattributes": _hidden_by_gitattributes,
    "hidden-and-deleted-later": _hidden_and_deleted_later,
    "hidden-by-the-machines-attributes": _hidden_by_the_machines_attributes,
    "hidden-by-a-text-converter": _hidden_by_a_text_converter,
    "tracked-gitleaks-files": _ignored_by_tracked_gitleaks_files,
    "gitleaks-allow-comment": _allow_comment,
    "git-replace": _replaced_content,
}


@pytest.mark.parametrize("arrange", list(LEAKS.values()), ids=list(LEAKS))
def test_the_history_scan_finds_a_key_in_any_commit(repo: Repo, tmp_path: Path, arrange: Arrange) -> None:
    """A made-up AWS key anywhere in the history fails the scan, whatever git or Gitleaks is told to overlook, and is
    not printed. That holds too when the person's git config colours git's output.
    """
    trick = arrange(repo, tmp_path)
    if trick.hides_from_log:
        log = repo.git("log", "-p", "--all", env=trick.env)
        assert PLANTED not in log, "the setup should hide the key from git's log, or this case proves nothing"

    result = repo.scan(env=trick.env)

    output = _output(result)
    assert "aws-access-token" in output, output
    assert result.returncode != 0, output
    assert PLANTED not in output, "the scan printed the key"

    # `color.ui=always` colours git's output in a pipe too, and Gitleaks can't read a coloured log. It goes on top of
    # the case's own global config, where the case has one.
    own = tmp_path / "gitconfig"
    settings = own.read_text(encoding="utf-8") if own.is_file() else ""
    coloured = {**trick.env, **_global_config(tmp_path, f'{settings}[color]\nui = "always"\n')}
    piped = repo.git("log", "-p", "--all", env=coloured)
    assert "\x1b[" in piped, "git should colour its piped output here, or the next scan proves nothing"

    again = repo.scan(env=coloured)

    output = _output(again)
    assert "aws-access-token" in output, output
    assert again.returncode != 0, output
    assert PLANTED not in output, "the scan printed the key"


def test_the_history_scan_passes_on_a_clean_history(repo: Repo, tmp_path: Path) -> None:
    """Commits without a secret, on two branches and with a deleted file, leave the scan green. Once git can't read
    all of that history, the scan fails: what Gitleaks never read is not clean.
    """
    repo.commit("app.cfg", CLEAN_LINE)
    repo.git("switch", "-qc", "side")
    repo.commit("side.txt", "Side.\n")
    repo.git("switch", "-q", "work")
    repo.delete("app.cfg")

    result = repo.scan()

    assert result.returncode == 0, _output(result)

    # Lose the deleted file's content: the repository still clones, but `git log -p` stops when it gets there.
    blob = repo.git("rev-parse", "HEAD~1:app.cfg").strip()
    lost = repo.root / ".git" / "objects" / blob[:2] / blob[2:]
    lost.chmod(0o644)  # git writes objects read-only, and Windows doesn't delete such a file
    lost.unlink()
    mirror = tmp_path / "mirror.git"
    cloned = _run(["git", "clone", "-q", "--mirror", str(repo.root), str(mirror)], tmp_path, _env())
    assert cloned.returncode == 0, f"the clone should still work:\n{_output(cloned)}"
    log = _run(["git", "log", "-p", "--all"], mirror, _env())
    assert log.returncode != 0, "git log should fail here, or the next scan proves nothing"

    unread = repo.scan()

    assert unread.returncode != 0, _output(unread)


def test_the_history_scan_refuses_a_shallow_clone(repo: Repo, tmp_path: Path) -> None:
    """A shallow clone lacks the commits, so a scan of it would pass without having read the history."""
    repo.commit("app.cfg", KEY_LINE)
    repo.delete("app.cfg")
    shallow = Repo(tmp_path / "shallow")
    cloned = _run(["git", "clone", "-q", "--depth", "1", repo.root.as_uri(), str(shallow.root)], tmp_path, _env())
    assert cloned.returncode == 0, _output(cloned)
    assert shallow.git("rev-parse", "--is-shallow-repository").strip() == "true"
    shallow.add_script()

    result = shallow.scan()

    output = _output(result)
    assert "shallow" in output.lower(), output
    assert result.returncode != 0, output
    assert PLANTED not in output


def test_the_history_scan_refuses_a_changed_install(repo: Repo, tmp_path: Path) -> None:
    """HOME decides which install the scan finds, so it checks the install, and names what to run, before using it."""
    home = tmp_path / "home"
    install = home / ".local/share/gitleaks/8.30.1"
    shutil.copytree(INSTALL, install)
    env = {"HOME": str(home), "USERPROFILE": str(home)}
    untouched = repo.scan(env=env)
    assert untouched.returncode == 0, f"an unchanged copy of the install must work:\n{_output(untouched)}"
    repo.commit("app.cfg", KEY_LINE)
    _write(install / "rules" / "gitleaks.toml", ALLOW_ALL)

    result = repo.scan(env=env)

    output = _output(result)
    assert result.returncode != 0, output
    assert "just setup" in output, output
    assert PLANTED not in output


def test_just_scan_history_runs_the_isolated_scan_and_just_check_leaves_it_out() -> None:
    """CI calls the recipe on its own: it is the backstop for the hook, not one of the checks of a working copy."""
    scan = _run(["just", "--dry-run", "scan-history"], REPO_ROOT, _env())

    assert scan.returncode == 0, _output(scan)
    commands = [line.strip() for line in scan.stderr.splitlines() if line.strip() and not line.startswith("#")]
    assert commands == ["uv run --no-sync python -I tools/gitleaks.py history"]
    check = _run(["just", "--dry-run", "check"], REPO_ROOT, _env())
    assert check.returncode == 0, _output(check)
    assert "gitleaks.py history" not in check.stderr
    assert "scan-history" not in check.stderr
