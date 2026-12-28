"""P0-03: import-linter keeps sut above qakit, and deptry finds no missing or unused dependency (section 22).

Every tool runs through `uv run` with the repo's environment. The seeded violation lives in a copy of
the packages in tmp_path; nothing here writes into the repo tree.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

LAYERS_CONTRACT = "SUT model sits on the kernel, never below it"


def _uv_run(*args: str, cwd: Path, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    """Run a tool from the repo's environment in `cwd`, which may be outside the repo."""
    return subprocess.run(
        ["uv", "run", "--no-sync", "--offline", "--project", str(REPO_ROOT), *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=300,
    )


def _output(result: subprocess.CompletedProcess[str]) -> str:
    return f"exit={result.returncode}\nstdout:\n{result.stdout}\nstderr:\n{result.stderr}"


def _lint_imports(cwd: Path, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return _uv_run("lint-imports", "--no-cache", "--no-logo", cwd=cwd, env=env)


def test_lint_imports_keeps_the_layers_contract_on_the_repo() -> None:
    """lint-imports passes on the repo and reports the sut-over-qakit layers contract as kept."""
    result = _lint_imports(REPO_ROOT)

    assert result.returncode == 0, _output(result)
    assert f"{LAYERS_CONTRACT} KEPT" in result.stdout, _output(result)


def test_lint_imports_breaks_the_layers_contract_when_qakit_imports_sut(tmp_path: Path) -> None:
    """In a copy of the packages where qakit imports sut, lint-imports fails and names the broken contract."""
    shutil.copy2(REPO_ROOT / "pyproject.toml", tmp_path / "pyproject.toml")
    shutil.copytree(REPO_ROOT / "packages", tmp_path / "packages", ignore=shutil.ignore_patterns("__pycache__"))
    (tmp_path / "packages" / "qakit" / "src" / "qakit" / "seeded.py").write_text("import sut\n")
    # The copied sources must win over the editable installs that point at the repo's own packages/.
    sources = [tmp_path / "packages" / name / "src" for name in ("qakit", "sut")]
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(map(str, sources))}

    result = _lint_imports(tmp_path, env)

    assert result.returncode == 1, _output(result)
    assert f"{LAYERS_CONTRACT} BROKEN" in result.stdout, _output(result)


def test_deptry_reports_no_missing_or_unused_dependency_at_the_root_and_in_every_member() -> None:
    """`deptry .` passes at the repo root and in each existing workspace member folder."""
    config = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text())
    member_globs = config["tool"]["uv"]["workspace"]["members"]
    members = sorted(path for glob in member_globs for path in REPO_ROOT.glob(glob) if path.is_dir())
    assert members, f"no workspace member folder matches {member_globs}"

    failures = []
    for folder in (REPO_ROOT, *members):
        result = _uv_run("deptry", ".", "--no-ansi", cwd=folder)
        if result.returncode != 0:
            failures.append(f"deptry in {folder.relative_to(REPO_ROOT).as_posix()}: {_output(result)}")

    assert not failures, "\n".join(failures)
