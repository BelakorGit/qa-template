"""P0-01: the root pyproject is the uv workspace from section 6.

These tests run uv as a subprocess on a throw-away copy of the workspace, so they never touch the
repo's own .venv. They use no network: every uv call is --offline and relies on the shared uv cache.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent

# The only files and folders the workspace needs, copied into the temp dir.
WORKSPACE_ENTRIES = ("pyproject.toml", "uv.lock", ".python-version", "packages")

PROBE_PYPROJECT = """\
[project]
name = "qakit-empty-probe"
version = "0.0.0"
requires-python = ">=3.12"
dependencies = []

[build-system]
requires = ["uv_build>=0.13.9,<0.14"]
build-backend = "uv_build"
"""


def _uv_env(venv: Path) -> dict[str, str]:
    """Environment for uv: a venv inside the temp dir, and no inherited VIRTUAL_ENV or UV_* variables but two.

    setup-uv sets those two in CI. They say where uv's cache and its Pythons are, which it can't fetch again offline.
    """
    kept = ("UV_CACHE_DIR", "UV_PYTHON_INSTALL_DIR")
    env = {k: v for k, v in os.environ.items() if k in kept or (k != "VIRTUAL_ENV" and not k.startswith("UV_"))}
    env["UV_PROJECT_ENVIRONMENT"] = str(venv)
    return env


def _run(args: list[str], cwd: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args, cwd=cwd, env=env, capture_output=True, encoding="utf-8", errors="replace", check=False, timeout=300
    )


def _output(result: subprocess.CompletedProcess[str]) -> str:
    return f"exit={result.returncode}\nstdout:\n{result.stdout}\nstderr:\n{result.stderr}"


def _venv_python(venv: Path) -> Path:
    return venv / "Scripts" / "python.exe" if sys.platform == "win32" else venv / "bin" / "python"


def _is_installed(venv: Path, distribution: str) -> bool:
    """Whether the environment holds the distribution.

    Importing its package proves nothing: uv installs a workspace member as a link to its folder, so once that folder
    is gone the import fails, uninstalled or not.
    """
    code = f"""\
import importlib.metadata
try:
    importlib.metadata.distribution({distribution!r})
except importlib.metadata.PackageNotFoundError:
    print("absent")
else:
    print("installed")
"""
    result = _run([str(_venv_python(venv)), "-c", code], venv, dict(os.environ))
    assert result.stdout.strip() in ("absent", "installed"), _output(result)
    return result.stdout.strip() == "installed"


class Workspace:
    """A temp copy of the workspace plus the uv environment to run it with."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.venv = root.parent / "venv"
        self.env = _uv_env(self.venv)

    def uv(self, *args: str) -> subprocess.CompletedProcess[str]:
        return _run(["uv", *args], self.root, self.env)

    def sync(self) -> subprocess.CompletedProcess[str]:
        return self.uv("sync", "--all-packages", "--offline")


@pytest.fixture
def workspace(tmp_path: Path) -> Workspace:
    """Copy only pyproject.toml, uv.lock, .python-version and packages/ (when present) into a fresh temp dir."""
    root = tmp_path / "ws"
    root.mkdir()
    for name in WORKSPACE_ENTRIES:
        source = REPO_ROOT / name
        if not source.exists():
            continue  # a missing entry (such as packages/ before it exists) shows up as a failed uv step below
        if source.is_dir():
            shutil.copytree(source, root / name, ignore=shutil.ignore_patterns("__pycache__", "*.egg-info", "dist"))
        else:
            shutil.copy2(source, root / name)
    return Workspace(root)


def test_workspace_syncs_on_python_314_and_imports_qakit_and_sut(workspace: Workspace) -> None:
    """The workspace installs on Python 3.14 and both empty packages import."""
    assert (workspace.root / ".python-version").read_text().strip() == "3.14"

    synced = workspace.sync()
    assert synced.returncode == 0, _output(synced)

    version = subprocess.run(
        [str(_venv_python(workspace.venv)), "-c", "import sys; print('%d.%d' % sys.version_info[:2])"],
        capture_output=True,
        encoding="utf-8",
        check=False,
        timeout=60,
    )
    assert version.stdout.strip() == "3.14", _output(version)

    imported = workspace.uv("run", "--offline", "python", "-c", "import qakit, sut")
    assert imported.returncode == 0, _output(imported)


def test_adding_and_deleting_an_empty_plugin_keeps_the_workspace_syncing(workspace: Workspace) -> None:
    """An empty plugins/ member installs when added and is uninstalled when its folder is deleted."""
    first = workspace.sync()
    assert first.returncode == 0, _output(first)
    assert not _is_installed(workspace.venv, "qakit-empty-probe")

    probe = workspace.root / "plugins" / "empty-probe"
    package = probe / "src" / "qakit_empty_probe"
    package.mkdir(parents=True)
    (probe / "pyproject.toml").write_text(PROBE_PYPROJECT)
    (package / "__init__.py").write_text('"""An empty plugin used only by this test."""\n')

    added = workspace.sync()
    assert added.returncode == 0, _output(added)
    assert _is_installed(workspace.venv, "qakit-empty-probe"), "the added plugin was not installed"

    shutil.rmtree(probe)
    assert _is_installed(workspace.venv, "qakit-empty-probe"), "only the sync uninstalls the plugin, not the deletion"

    removed = workspace.sync()
    assert removed.returncode == 0, _output(removed)
    assert not _is_installed(workspace.venv, "qakit-empty-probe"), "the deleted plugin is still installed"


def test_lockfile_is_current_and_release_cooldown_is_kept() -> None:
    """uv.lock matches pyproject.toml, the 7 day cooldown is set, and the members and sources match section 6."""
    locked = _run(["uv", "lock", "--check", "--offline"], REPO_ROOT, _uv_env(REPO_ROOT.parent / "unused-venv"))
    assert locked.returncode == 0, _output(locked)

    config = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text())
    uv_config = config["tool"]["uv"]
    assert uv_config["exclude-newer"] == "7 days"
    assert uv_config.get("workspace", {}).get("members") == ["packages/*", "plugins/*", "apps/*", "qa_pipeline"]
    assert uv_config.get("sources") == {"qakit": {"workspace": True}, "sut": {"workspace": True}}
    assert config["project"]["dependencies"] == ["qakit", "sut"]
