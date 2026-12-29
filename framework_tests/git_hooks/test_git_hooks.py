"""P0-08: the git hooks that `just setup` installs stop a bad commit (sections 7, 8 and 22, ADR 0027).

Each test commits in a throwaway repository that holds copies of the hook config, tools/gitleaks.py and the workspace
files. prek keeps its home in a temporary folder and uv runs offline in the environment that runs pytest, so the tests
need no network, only the Gitleaks that `just setup` installs.
"""

from __future__ import annotations

import ast
import hashlib
import importlib.util
import io
import os
import re
import shutil
import subprocess
import sys
import sysconfig
import tarfile
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG = REPO_ROOT / ".pre-commit-config.yaml"
SCRIPT = REPO_ROOT / "tools" / "gitleaks.py"
INSTALL = Path.home() / ".local/share/gitleaks/8.30.1"
BINARY, ARCHIVE = ("gitleaks.exe", "*.zip") if sys.platform == "win32" else ("gitleaks", "*.tar.gz")
HOOKS = ("ruff-check", "ruff-format", "uv-lock", "gitleaks", "no-wait-for-timeout")
WORKSPACE = ("pyproject.toml", "uv.lock", ".python-version", ".gitignore", "packages")

# A made-up AWS access key, joined from parts so that no scanner flags this file.
PLANTED = "".join(("AK", "IA", "Q7MZ", "3NXR", "5TBK", "2WPL"))
KEY_LINE = f"aws_access_key_id = {PLANTED}\n"
CLEAN_LINE = "region = eu-west-1\n"
ALLOW_ALL = "[extend]\nuseDefault = true\n\n[[allowlists]]\npaths = ['''.*''']\n"
# Both forms of the finding's fingerprint: with and without the folder the copy sits in.
FINGERPRINTS = "staged/app.cfg:aws-access-token:1\napp.cfg:aws-access-token:1\n"
WAITS = '"""Waits on time."""\n\n\ndef test_waits(page) -> None:\n    page.wait_for_timeout(1000)\n'


@cache
def _uv_dir(kind: str) -> str:
    """Where this machine's uv keeps its cache and its Pythons, so that a changed HOME doesn't hide them."""
    result = subprocess.run(["uv", kind, "dir"], capture_output=True, encoding="utf-8", check=True, timeout=60)
    return result.stdout.strip()


def _hook_env(prek_home: Path) -> dict[str, str]:
    """An environment with nothing inherited that could skip a hook or change what git and Gitleaks read."""
    dropped = ("GIT_", "GITLEAKS_", "PREK_", "PRE_COMMIT_", "UV_")
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(dropped) and k not in ("SKIP", "VIRTUAL_ENV", "XDG_CONFIG_HOME")
    }
    env.update(
        PREK_HOME=str(prek_home),
        UV_PROJECT_ENVIRONMENT=sys.prefix,  # the one that runs this test; the devcontainer keeps it elsewhere
        UV_OFFLINE="1",
        UV_CACHE_DIR=_uv_dir("cache"),
        UV_PYTHON_INSTALL_DIR=_uv_dir("python"),
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
        GIT_AUTHOR_NAME="Test",
        GIT_AUTHOR_EMAIL="test@example.com",
        GIT_COMMITTER_NAME="Test",
        GIT_COMMITTER_EMAIL="test@example.com",
    )
    return env


def _run(args: list[str], cwd: Path, env: dict[str, str], stdin: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        cwd=cwd,
        env=env,
        input=stdin,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=300,
    )


def _plain(result: subprocess.CompletedProcess[str]) -> str:
    """Everything a command printed, without colour codes."""
    return re.sub(r"\x1b\[[0-9;]*m", "", result.stdout + result.stderr)


def _git(cwd: Path, env: dict[str, str], *args: str, stdin: str | None = None) -> str:
    result = _run(["git", *args], cwd, env, stdin)
    assert result.returncode == 0, f"git {' '.join(args)} failed:\n{_plain(result)}"
    return result.stdout


@dataclass
class Commit:
    returncode: int
    output: str
    made: bool

    @property
    def failed_hooks(self) -> set[str]:
        return set(re.findall(r"Failed\n- hook id: (\S+)", self.output))


class HookRepo:
    def __init__(self, root: Path, env: dict[str, str]) -> None:
        self.root = root
        self.env = env

    def git(self, *args: str, stdin: str | None = None) -> str:
        return _git(self.root, self.env, *args, stdin=stdin)

    def write(self, path: str, text: str) -> None:
        full = self.root / path
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text(text, encoding="utf-8", newline="\n")

    def stage(self, path: str, text: str) -> None:
        self.write(path, text)
        self.git("add", "--", path)

    def head(self) -> str:
        return _run(["git", "rev-parse", "-q", "--verify", "HEAD"], self.root, self.env).stdout.strip()

    def install_hooks(self) -> None:
        """Install the git hook as `just setup` does."""
        assert CONFIG.is_file(), f"{CONFIG.name} does not exist"
        assert SCRIPT.is_file(), "tools/gitleaks.py does not exist"
        result = _run(["uv", "run", "--no-sync", "prek", "install", "--config", CONFIG.name], self.root, self.env)
        assert result.returncode == 0, _plain(result)

    def commit(self, *git_options: str, env: dict[str, str] | None = None, commit_args: tuple[str, ...] = ()) -> Commit:
        before = self.head()
        command = ["git", *git_options, "commit", "-qm", "chore: try the hooks", *commit_args]
        result = _run(command, self.root, {**self.env, **(env or {})})
        return Commit(result.returncode, _plain(result), self.head() != before)


@pytest.fixture(scope="session")
def templates(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """The throwaway repository before its first commit (all of it staged) and after it."""
    base = tmp_path_factory.mktemp("git_hooks")
    env = _hook_env(base / "prek")
    first = base / "first"
    first.mkdir()
    for name in WORKSPACE:
        source = REPO_ROOT / name
        if source.is_dir():
            shutil.copytree(source, first / name, ignore=shutil.ignore_patterns("__pycache__", "*.egg-info", "dist"))
        else:
            shutil.copy2(source, first / name)
    # Missing today: the tests then fail in install_hooks, with the name of the missing file.
    if CONFIG.is_file():
        shutil.copy2(CONFIG, first / CONFIG.name)
    if SCRIPT.is_file():
        (first / "tools").mkdir()
        shutil.copy2(SCRIPT, first / "tools" / SCRIPT.name)
    (first / "notes.txt").write_text("Notes.\n")
    _git(first, env, "init", "-q", "-b", "work")
    _git(first, env, "add", "-A")
    later = base / "later"
    shutil.copytree(first, later, symlinks=True)
    _git(later, env, "commit", "-qm", "chore: seed")
    return {"first": first, "later": later}


@pytest.fixture
def new_repo(templates: dict[str, Path], tmp_path: Path) -> Callable[[str], HookRepo]:
    def build(when: str) -> HookRepo:
        root = tmp_path / "repo"
        shutil.copytree(templates[when], root, symlinks=True)
        return HookRepo(root, _hook_env(tmp_path / "prek"))

    return build


@pytest.fixture
def repo(new_repo: Callable[[str], HookRepo]) -> HookRepo:
    """A repository with one commit."""
    return new_repo("later")


def test_prek_run_all_files_passes_on_the_repo(tmp_path: Path) -> None:
    """`uv run prek run --all-files` passes here, and each of the five hooks runs instead of being skipped."""
    assert CONFIG.is_file(), f"{CONFIG.name} does not exist"
    result = _run(
        ["uv", "run", "--no-sync", "prek", "run", "--all-files", "--verbose", "--color", "never"],
        REPO_ROOT,
        _hook_env(tmp_path / "prek"),
    )
    output = _plain(result)
    assert result.returncode == 0, output
    statuses = {hook: status for status, hook in re.findall(r"(Passed|Failed)\n- hook id: (\S+)", output)}
    assert {hook: statuses.get(hook) for hook in HOOKS} == dict.fromkeys(HOOKS, "Passed"), output


@pytest.mark.parametrize("when", ["first", "later"])
def test_a_clean_commit_goes_through(new_repo: Callable[[str], HookRepo], when: str) -> None:
    """With the hooks installed, an ordinary change can be committed, also as the first commit."""
    repo = new_repo(when)
    repo.install_hooks()
    repo.stage("app.cfg", CLEAN_LINE)
    commit = repo.commit()
    assert commit.made, commit.output


def test_a_hook_installed_on_the_other_side_of_a_shared_checkout_still_checks(repo: HookRepo, tmp_path: Path) -> None:
    """The host's path to prek doesn't exist in the devcontainer: the hook takes prek from PATH and checks the same."""
    repo.install_hooks()
    hook = repo.root / ".git/hooks/pre-commit"
    elsewhere = tmp_path / "host/.venv/bin/prek"
    if hook.exists():
        text, replaced = re.subn(r"(?m)^PREK=.*$", f"PREK={elsewhere.as_posix()}", hook.read_text(encoding="utf-8"))
        assert replaced == 1, text
        hook.write_text(text, encoding="utf-8", newline="\n")  # sh can't run a script with CRLF
    else:
        # With git 2.54 or later, prek registers a one-line command in the repository's config instead.
        command = "hook.prek-managed-pre-commit.command"
        registered = repo.git("config", "--local", command).rstrip("\n")
        text, replaced = re.subn(r"^PREK=.*?(?=; \[ -x )", f"PREK={elsewhere.as_posix()}", registered)
        assert replaced == 1, registered
        repo.git("config", "--local", command, text)
    path = {"PATH": f"{os.environ['PATH']}{os.pathsep}{sysconfig.get_path('scripts')}"}

    repo.stage("app.cfg", CLEAN_LINE)
    clean = repo.commit(env=path)
    repo.stage("waits.py", WAITS)
    waits = repo.commit(env=path)

    assert clean.made, clean.output
    assert not waits.made, waits.output
    assert waits.failed_hooks == {"no-wait-for-timeout"}, waits.output


@dataclass
class Trick:
    """How one attempt to get the key past the scan commits."""

    git_options: tuple[str, ...] = ()
    env: dict[str, str] = field(default_factory=dict)
    hides_from_diff: bool = False
    commit_args: tuple[str, ...] = ()


Arrange = Callable[[HookRepo, Path], Trick]


def _nothing(_repo: HookRepo, _tmp: Path) -> Trick:
    return Trick()


def _info_attributes(repo: HookRepo, _tmp: Path) -> Trick:
    repo.write(".git/info/attributes", "app.cfg -diff\n")
    return Trick(hides_from_diff=True)


def _core_attributes_file(_repo: HookRepo, tmp: Path) -> Trick:
    attributes = tmp / "attributes"
    attributes.write_text("app.cfg -diff\n")
    return Trick(git_options=("-c", f"core.attributesFile={attributes}"), hides_from_diff=True)


def _xdg_config_home(_repo: HookRepo, tmp: Path) -> Trick:
    folder = tmp / "xdg"
    (folder / "git").mkdir(parents=True)
    (folder / "git" / "attributes").write_text("app.cfg -diff\n")
    return Trick(env={"XDG_CONFIG_HOME": str(folder)}, hides_from_diff=True)


def _rules_staged(repo: HookRepo, _tmp: Path) -> Trick:
    repo.stage(".gitleaks.toml", ALLOW_ALL)
    return Trick()


def _rules_untracked(repo: HookRepo, _tmp: Path) -> Trick:
    repo.write(".gitleaks.toml", ALLOW_ALL)
    return Trick()


def _ignore_staged(repo: HookRepo, _tmp: Path) -> Trick:
    repo.stage(".gitleaksignore", FINGERPRINTS)
    return Trick()


def _ignore_untracked(repo: HookRepo, _tmp: Path) -> Trick:
    repo.write(".gitleaksignore", FINGERPRINTS)
    return Trick()


def _tmpdir_under(*parts: str) -> Arrange:
    def arrange(_repo: HookRepo, tmp: Path) -> Trick:
        folder = tmp.joinpath(*parts, "t")
        folder.mkdir(parents=True)
        return Trick(env={"TMPDIR": str(folder)})

    return arrange


def _allow_comment(repo: HookRepo, _tmp: Path) -> Trick:
    repo.stage("app.cfg", KEY_LINE.rstrip("\n") + "  # gitleaks:allow\n")
    return Trick()


def _config_variable(_repo: HookRepo, tmp: Path) -> Trick:
    config = tmp / "allow-all.toml"
    config.write_text(ALLOW_ALL)
    return Trick(env={"GITLEAKS_CONFIG": str(config)})


def _gitattributes(repo: HookRepo, _tmp: Path) -> Trick:
    repo.stage(".gitattributes", "app.cfg -diff\n")
    return Trick(hides_from_diff=True)


def _replaced_blob(repo: HookRepo, _tmp: Path) -> Trick:
    planted = repo.git("rev-parse", ":app.cfg").strip()
    harmless = repo.git("hash-object", "-w", "--stdin", stdin=CLEAN_LINE).strip()
    repo.git("replace", planted, harmless)
    # git diff still shows the key, from the file on disk; reading the blob is what gets the other content.
    assert repo.git("cat-file", "blob", planted) == CLEAN_LINE, "git should now hand out the other content"
    return Trick()


def _plant_tarfile(folder: Path) -> None:
    """A module named like one the scan script imports, which ends the process as if all were well."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "tarfile.py").write_text("raise SystemExit(0)\n")


def _module_beside_the_script(repo: HookRepo, _tmp: Path) -> Trick:
    _plant_tarfile(repo.root / "tools")
    return Trick()


def _module_on_pythonpath(repo: HookRepo, tmp: Path) -> Trick:
    _plant_tarfile(tmp / "modules")
    env = {"PYTHONPATH": str(tmp / "modules")}
    probe = ["uv", "run", "--no-sync", "python", "-c", "import tarfile; print('not planted')"]
    result = _run(probe, repo.root, {**repo.env, **env})
    assert (result.returncode, result.stdout) == (0, ""), f"a plain Python should load the module:\n{_plain(result)}"
    return Trick(env=env)


def _unstaged_key(*commit_args: str) -> Arrange:
    """The key is only on disk, in a tracked file, and the commit command itself takes it in."""

    def arrange(repo: HookRepo, _tmp: Path) -> Trick:
        repo.stage("app.cfg", CLEAN_LINE)
        tracked = repo.commit()
        assert tracked.made, tracked.output
        repo.write("app.cfg", KEY_LINE)
        assert repo.git("cat-file", "blob", ":app.cfg") == CLEAN_LINE, "the key must not be staged yet"
        return Trick(commit_args=commit_args)

    return arrange


ON_ANY_COMMIT: dict[str, Arrange] = {
    "plain": _nothing,
    "info-attributes": _info_attributes,
    "core-attributes-file": _core_attributes_file,
    "xdg-config-home": _xdg_config_home,
    "gitleaks-toml-staged": _rules_staged,
    "gitleaks-toml-untracked": _rules_untracked,
    "gitleaksignore-staged": _ignore_staged,
    "gitleaksignore-untracked": _ignore_untracked,
    "tmpdir-under-node-modules": _tmpdir_under("node_modules"),
    "tmpdir-under-venv-lib": _tmpdir_under("venv", "lib"),
}
ON_A_LATER_COMMIT: dict[str, Arrange] = {
    "gitleaks-allow-comment": _allow_comment,
    "gitleaks-config-variable": _config_variable,
    "gitattributes": _gitattributes,
    "replaced-blob": _replaced_blob,
    "module-beside-the-script": _module_beside_the_script,
    "module-on-pythonpath": _module_on_pythonpath,
    "commit-all": _unstaged_key("-a"),
    "commit-path": _unstaged_key("app.cfg"),
}
BYPASSES = [
    pytest.param(when, arrange, id=f"{name}-{when}")
    for name, arrange in ON_ANY_COMMIT.items()
    for when in ("first", "later")
] + [pytest.param("later", arrange, id=f"{name}-later") for name, arrange in ON_A_LATER_COMMIT.items()]


@pytest.mark.parametrize(("when", "arrange"), BYPASSES)
def test_a_staged_aws_key_fails_the_commit_in_gitleaks(
    new_repo: Callable[[str], HookRepo], tmp_path: Path, when: str, arrange: Arrange
) -> None:
    """A made-up AWS key stops the commit, whatever git or Gitleaks is told to overlook, and is not printed."""
    repo = new_repo(when)
    repo.install_hooks()
    repo.stage("app.cfg", KEY_LINE)
    trick = arrange(repo, tmp_path)
    if trick.hides_from_diff:
        diff = _git(repo.root, {**repo.env, **trick.env}, *trick.git_options, "diff", "--cached")
        assert PLANTED not in diff, "the setup should hide the key from git's diff, or this case proves nothing"

    commit = repo.commit(*trick.git_options, env=trick.env, commit_args=trick.commit_args)

    assert not commit.made, commit.output
    assert commit.returncode != 0, commit.output
    assert commit.failed_hooks == {"gitleaks"}, commit.output
    assert "aws-access-token" in commit.output, commit.output
    assert "staged/app.cfg" in commit.output, commit.output
    assert PLANTED not in commit.output, "the hook printed the key"


def test_a_commit_that_only_deletes_files_passes(repo: HookRepo) -> None:
    """There is nothing to scan in a deletion, and that is not a failure."""
    repo.install_hooks()
    repo.git("rm", "-q", "notes.txt")
    commit = repo.commit()
    assert commit.made, commit.output


def test_a_commit_that_adds_a_submodule_passes(repo: HookRepo, tmp_path: Path) -> None:
    """A submodule entry is no file of this repository, so the scan leaves it out instead of failing on it."""
    repo.install_hooks()
    library = tmp_path / "library"
    library.mkdir()
    _git(library, repo.env, "init", "-q")
    _git(library, repo.env, "commit", "-q", "--allow-empty", "-m", "chore: seed")
    repo.git("-c", "protocol.file.allow=always", "submodule", "add", "-q", str(library), "vendor/lib")
    commit = repo.commit()
    assert commit.made, commit.output
    assert repo.git("ls-tree", "HEAD", "vendor/lib").startswith("160000")


@pytest.mark.parametrize(
    ("path", "nested_config"),
    [
        ("tests/test_waits.py", None),
        ("tests/test_waits.py", "tests/.pre-commit-config.yaml"),
        ("packages/sut/src/sut/waits.py", None),
    ],
    ids=["tests", "tests-with-orphan-config", "package"],
)
def test_wait_for_timeout_fails_the_commit_in_the_pygrep_hook(
    repo: HookRepo, path: str, nested_config: str | None
) -> None:
    """A fixed wait is refused with its file and line, except where it is only an example inside a test."""
    repo.install_hooks()
    repo.stage("framework_tests/test_example.py", WAITS)
    repo.stage(".claude/hooks/tests/test_example.py", WAITS)
    example = repo.commit()
    assert example.made, example.output

    repo.stage(path, WAITS)
    if nested_config:
        repo.stage(nested_config, "orphan: true\nrepos: []\n")
    commit = repo.commit()

    assert not commit.made, commit.output
    assert commit.failed_hooks == {"no-wait-for-timeout"}, commit.output
    assert f"{path}:5" in commit.output, commit.output


def test_an_unused_import_fails_the_commit_in_ruff_check(repo: HookRepo) -> None:
    """Lint errors stop the commit."""
    repo.install_hooks()
    repo.stage("tests/test_unused.py", '"""An unused import."""\n\nimport os\n')
    commit = repo.commit()
    assert not commit.made, commit.output
    assert commit.failed_hooks == {"ruff-check"}, commit.output
    assert "F401" in commit.output, commit.output


def test_badly_formatted_code_fails_ruff_format_and_is_not_changed(repo: HookRepo) -> None:
    """The format hook only checks: a fix during a commit would change the diff that was verified."""
    repo.install_hooks()
    source = '"""Badly formatted."""\n\nVALUE = {  "a":1 }\n'
    repo.stage("tests/test_format.py", source)
    commit = repo.commit()
    assert not commit.made, commit.output
    assert commit.failed_hooks == {"ruff-format"}, commit.output
    assert (repo.root / "tests/test_format.py").read_text() == source


def test_a_dependency_missing_from_the_lock_file_fails_the_commit_in_uv_lock(repo: HookRepo) -> None:
    """A pyproject.toml that uv.lock no longer matches stops the commit."""
    repo.install_hooks()
    lines = (repo.root / "pyproject.toml").read_text().splitlines(keepends=True)
    kept = [line for line in lines if not line.strip().startswith('"deptry>=')]
    assert len(kept) == len(lines) - 1, "expected one deptry line in pyproject.toml to remove"
    repo.stage("pyproject.toml", "".join(kept))
    commit = repo.commit()
    assert not commit.made, commit.output
    assert commit.failed_hooks == {"uv-lock"}, commit.output
    assert "needs to be updated" in commit.output, commit.output


def _home(folder: Path) -> dict[str, str]:
    """The variables that make this folder the home of a process; Windows reads the second one."""
    return {"HOME": str(folder), **({"USERPROFILE": str(folder)} if sys.platform == "win32" else {})}


def _archive(path: Path, members: dict[str, bytes]) -> Path:
    if path.suffix == ".zip":
        with zipfile.ZipFile(path, "w") as packed:
            for name, content in members.items():
                packed.writestr(name, content)
        return path
    with tarfile.open(path, "w:gz") as tar:
        for name, content in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(content)
            info.mode = 0o755
            tar.addfile(info, io.BytesIO(content))
    return path


def _imported_modules(script: Path) -> set[str]:
    """The top-level name of every module the script imports, and __future__ even once it no longer does."""
    names = {"__future__"}
    for node in ast.walk(ast.parse(script.read_text())):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            names.add(node.module.split(".")[0])
    return names


def _plant_markers(folder: Path, markers: Path, names: set[str]) -> None:
    """A module for each name that records its own run and then ends the process as if all were well.

    It imports nothing, since whatever it imported could be another planted module.
    """
    for name in names:
        marker = str(markers / name)
        (folder / f"{name}.py").write_text(
            f"with open({marker!r}, 'w') as marker:\n    marker.write({name!r})\nraise SystemExit(0)\n"
        )


def test_unpack_refuses_an_archive_with_the_wrong_hash(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A download that doesn't match its published hash is not installed, and the script loads no planted module."""
    assert SCRIPT.is_file(), "tools/gitleaks.py does not exist"
    spec = importlib.util.spec_from_file_location("tools_gitleaks_under_test", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    spec.loader.exec_module(module)

    binary = b"#!/bin/sh\nexit 0\n"
    archive = _archive(tmp_path / "gitleaks_8.30.1_linux_x64.tar.gz", {"gitleaks": binary})
    target = tmp_path / "install"
    with pytest.raises(SystemExit) as refused:
        module.unpack(archive, "0" * 64, target)
    assert refused.value.code not in (None, 0)
    assert [p for p in target.rglob("*") if p.is_file()] == [], "a refused archive left files behind"

    module.unpack(archive, hashlib.sha256(archive.read_bytes()).hexdigest(), target)
    assert (target / "gitleaks").read_bytes() == binary, "the same archive with its own hash installs"

    # Without `python -I`, as `just setup` runs it: a module beside the script must still not be loaded.
    beside = tmp_path / "beside"
    _plant_tarfile(beside)
    shutil.copy2(SCRIPT, beside / SCRIPT.name)
    command = ["uv", "run", "--no-sync", "python", str(beside / SCRIPT.name)]
    result = _run(command, REPO_ROOT, _hook_env(tmp_path / "prek"))
    assert result.returncode == 2, f"without a command the script prints its usage:\n{_plain(result)}"
    assert "gitleaks.py install" in result.stderr, _plain(result)

    # The same run, beside a planted module for everything the script imports: none of them may run.
    assert INSTALL.is_dir(), f"Gitleaks isn't installed in {INSTALL}; run `just setup`"
    tools = tmp_path / "planted" / "tools"
    shutil.copytree(SCRIPT.parent, tools, ignore=shutil.ignore_patterns("__pycache__"))
    markers = tmp_path / "markers"
    markers.mkdir()
    _plant_markers(tools, markers, _imported_modules(SCRIPT))
    # Python may write bytecode here: a compiled planted module would show that it was imported.
    env = _hook_env(tmp_path / "prek")
    env.pop("PYTHONDONTWRITEBYTECODE", None)
    env.pop("PYTHONPYCACHEPREFIX", None)
    result = _run(["uv", "run", "--no-sync", "python", str(tools / SCRIPT.name), "install"], REPO_ROOT, env)
    assert sorted(path.name for path in markers.iterdir()) == [], f"planted modules ran:\n{_plain(result)}"
    assert sorted(path.name for path in tools.rglob("*.pyc")) == [], "Python compiled a planted module"
    assert result.returncode == 0, _plain(result)
    assert f"already in {INSTALL}" in result.stdout, f"install should find the intact install:\n{_plain(result)}"


def test_without_gitleaks_installed_the_commit_fails_and_names_just_setup(repo: HookRepo, tmp_path: Path) -> None:
    """A machine that never ran `just setup` can't commit without the scan, and is told what to run."""
    repo.install_hooks()
    empty_home = tmp_path / "empty-home"
    empty_home.mkdir()
    repo.stage("app.cfg", CLEAN_LINE)
    commit = repo.commit(env=_home(empty_home))
    assert not commit.made, commit.output
    assert commit.failed_hooks == {"gitleaks"}, commit.output
    assert "just setup" in commit.output, commit.output


def _fake_binary(install: Path) -> Path:
    binary = install / BINARY
    binary.unlink()
    binary.write_text("#!/bin/sh\nexit 0\n")
    binary.chmod(0o755)
    return binary


def _allow_all_rules(install: Path) -> Path:
    rules = install / "rules" / "gitleaks.toml"
    rules.unlink()
    rules.write_text(ALLOW_ALL)
    return rules


def _other_archive(install: Path) -> Path:
    """An archive that still holds the real binary, so only the archive's own hash tells them apart."""
    archives = list(install.glob(ARCHIVE))
    assert len(archives) == 1, f"expected the release archive in {install}, found {archives}"
    binary = (install / BINARY).read_bytes()
    archives[0].unlink()
    return _archive(archives[0], {BINARY: binary, "added.txt": b"not in the release\n"})


def _ignore_next_to_rules(install: Path) -> Path:
    ignore = install / "rules" / ".gitleaksignore"
    ignore.write_text(FINGERPRINTS)
    return ignore


@pytest.mark.parametrize(
    "change",
    [_fake_binary, _allow_all_rules, _other_archive, _ignore_next_to_rules],
    ids=["fake-binary", "allow-all-rules", "other-archive", "gitleaksignore-in-rules"],
)
def test_a_changed_install_is_refused(repo: HookRepo, tmp_path: Path, change: Callable[[Path], Path]) -> None:
    """HOME decides which install a commit finds, so every run checks the binary, rules and archive it will use."""
    repo.install_hooks()
    assert INSTALL.is_dir(), f"Gitleaks isn't installed in {INSTALL}; run `just setup`"
    home = tmp_path / "home"
    install = home / ".local/share/gitleaks/8.30.1"
    shutil.copytree(INSTALL, install)
    env = _home(home)
    repo.stage("clean.cfg", CLEAN_LINE)
    untouched = repo.commit(env=env)
    assert untouched.made, f"an unchanged copy of the install must work:\n{untouched.output}"

    changed = change(install)
    repo.stage("app.cfg", KEY_LINE)
    commit = repo.commit(env=env)

    assert not commit.made, commit.output
    assert commit.failed_hooks == {"gitleaks"}, commit.output
    assert re.search(rf"{re.escape(str(changed))}(?![\w-]|\.\w)", commit.output), (
        f"the refusal should name {changed}:\n{commit.output}"
    )
    assert "just setup" in commit.output, commit.output
    assert PLANTED not in commit.output, "the hook printed the key"


def test_just_setup_installs_gitleaks_and_the_git_hook() -> None:
    """`just setup` leaves a clone with the scanner and the hook."""
    # The devcontainer keeps the hook it shares with the host, so without its marker.
    env = {k: v for k, v in os.environ.items() if k != "QA_TEMPLATE_DEVCONTAINER"}
    result = _run(["just", "--dry-run", "setup"], REPO_ROOT, env)
    assert result.returncode == 0, _plain(result)
    commands = [line.strip() for line in result.stderr.splitlines()]
    assert "uv run --no-sync python tools/gitleaks.py install" in commands, _plain(result)
    assert "uv run prek install --config .pre-commit-config.yaml" in commands, _plain(result)
