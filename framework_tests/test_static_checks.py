"""P0-02: ruff and pyright run the section 22 rule sets.

Every command runs through `uv run` from the repo root. Nothing here writes into the repo tree:
code probes are fed to ruff on stdin (`--stdin-filename` makes ruff pick the config of that path),
and the pyright probes live in tmp_path next to a copy of the repo's [tool.pyright] table.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# Settings that point at the repo's own .venv; the copy in tmp_path must not use them.
VENV_KEYS = ("venvPath", "venv")

# A hook-kit file: shell=True is S602, and comparing with a bare 42 is PLR2004. The seed's default
# rules (E4, E7, E9, F) select neither code.
HOOK_PROBE = """\
import subprocess


def run(cmd: str, count: int) -> bool:
    subprocess.run(cmd, shell=True, check=False)
    return count > 42
"""

SLEEP_PROBE = """\
import time


def test_waits() -> None:
    time.sleep(1)
"""

# Untyped parameters: only strict mode reports them.
UNTYPED_PROBE = """\
def add(a, b):
    return a + b
"""


def _uv_run(*args: str, cwd: Path = REPO_ROOT, stdin: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["uv", "run", "--no-sync", "--offline", *args],
        cwd=cwd,
        input=stdin,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=300,
    )


def _output(result: subprocess.CompletedProcess[str]) -> str:
    return f"exit={result.returncode}\nstdout:\n{result.stdout}\nstderr:\n{result.stderr}"


def _ruff_stdin(filename: str, source: str) -> list[dict[str, object]]:
    """Lint `source` as if it were the file `filename` and return ruff's diagnostics (the tool must run)."""
    # --force-exclude: without it ruff lints a --stdin-filename path even when the config excludes it.
    result = _uv_run(
        "ruff",
        "check",
        "--output-format",
        "json",
        "--no-cache",
        "--force-exclude",
        "--stdin-filename",
        filename,
        "-",
        stdin=source,
    )
    assert result.returncode in (0, 1), f"ruff did not run:\n{_output(result)}"
    diagnostics: list[dict[str, object]] = json.loads(result.stdout)
    return diagnostics


def _pyright(project: Path, *options: str) -> tuple[subprocess.CompletedProcess[str], dict[str, object]]:
    result = _uv_run("pyright", "--outputjson", "-p", str(project), *options)
    assert result.returncode in (0, 1), f"pyright did not run:\n{_output(result)}"
    report: dict[str, object] = json.loads(result.stdout)
    return result, report


def _rules_by_file(report: dict[str, object], root: Path) -> dict[str, set[str]]:
    """Map each probe file (relative to root) to the pyright rules it was reported for."""
    found: dict[str, set[str]] = {}
    diagnostics = report["generalDiagnostics"]
    assert isinstance(diagnostics, list)
    for item in diagnostics:
        relative = Path(item["file"]).relative_to(root).as_posix()
        found.setdefault(relative, set()).add(item.get("rule", ""))
    return found


def test_section_22_ruff_rules_are_active_and_the_whole_tree_is_clean() -> None:
    """A hook-kit probe trips a security (S) rule and a pylint (PL) rule, and ruff check and format pass everywhere."""
    codes = {str(d["code"]) for d in _ruff_stdin(".claude/hooks/probe.py", HOOK_PROBE)}
    assert "S602" in codes, f"the security rules (S) are not selected; got {sorted(codes)}"
    assert "PLR2004" in codes, f"the pylint rules (PL) are not selected; got {sorted(codes)}"

    listed = _uv_run("ruff", "check", "--show-files", ".")
    assert listed.returncode == 0, _output(listed)
    assert ".claude/hooks/checks.py" in listed.stdout.replace("\\", "/"), (
        f"ruff check does not cover .claude/hooks (is .claude excluded?):\n{_output(listed)}"
    )

    checked = _uv_run("ruff", "check", "--no-cache", ".")
    assert checked.returncode == 0, _output(checked)
    formatted = _uv_run("ruff", "format", "--check", "--no-cache", ".")
    assert formatted.returncode == 0, _output(formatted)


def test_pyright_is_strict_for_packages_only_and_the_repo_is_clean(tmp_path: Path) -> None:
    """An untyped function is an error under packages/ but not under tests/, and pyright passes on the repo."""
    config = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text())["tool"]["pyright"]
    for key in VENV_KEYS:
        config.pop(key, None)
    (tmp_path / "pyrightconfig.json").write_text(json.dumps(config))
    for probe in (tmp_path / "packages" / "x" / "probe.py", tmp_path / "tests" / "probe.py"):
        probe.parent.mkdir(parents=True)
        probe.write_text(UNTYPED_PROBE)

    _, report = _pyright(tmp_path)
    probe_summary = report["summary"]
    assert isinstance(probe_summary, dict)
    assert probe_summary["filesAnalyzed"] == 2, f"pyright did not read both probes: {probe_summary}"
    rules = _rules_by_file(report, tmp_path)
    assert "reportMissingParameterType" in rules.get("packages/x/probe.py", set()), (
        f"strict mode is not on for packages/; reported {rules}"
    )
    assert "reportMissingParameterType" not in rules.get("tests/probe.py", set()), (
        f"strict mode leaked into tests/; reported {rules}"
    )

    # The environment that runs this test: in the devcontainer it isn't the checkout's .venv.
    repo_result, repo_report = _pyright(REPO_ROOT, "--venvpath", str(Path(sys.prefix).parent))
    summary = repo_report["summary"]
    assert isinstance(summary, dict)
    assert repo_result.returncode == 0, _output(repo_result)
    assert summary["errorCount"] == 0, _output(repo_result)


def test_time_sleep_in_a_test_file_is_banned_with_tid251() -> None:
    """Linting a test file that calls time.sleep(1) reports TID251 with the section 22 message and fails."""
    result = _uv_run(
        "ruff",
        "check",
        "--output-format",
        "json",
        "--no-cache",
        "--stdin-filename",
        "tests/test_sleep.py",
        "-",
        stdin=SLEEP_PROBE,
    )
    assert result.returncode != 0, f"ruff accepted time.sleep in tests/:\n{_output(result)}"
    diagnostics = json.loads(result.stdout) if result.stdout.strip() else []
    banned = [d for d in diagnostics if d["code"] == "TID251"]
    assert banned, f"no TID251 reported; got {[d['code'] for d in diagnostics]}\n{_output(result)}"
    assert "Wait on state: expect() or qakit.eventually()." in banned[0]["message"]
