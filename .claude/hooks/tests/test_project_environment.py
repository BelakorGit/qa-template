"""P0-09: the kit takes ruff and pyright from the environment uv uses.

The devcontainer keeps its environment outside the checkout and names it in UV_PROJECT_ENVIRONMENT. The checkout's .venv
then belongs to the host, and its scripts name a Python that isn't in the container.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from conftest import Repo

VARIABLE = "UV_PROJECT_ENVIRONMENT"
SOURCE = "def double(x):\n    return 2 * x\n"
FAKE_TOOL = """#!{python}
import json, sys

with open({log!r}, "a", encoding="utf-8") as log:
    log.write(json.dumps(sys.argv) + "\\n")
"""


def fake_tools(environment: Path, log: Path, *names: str) -> None:
    """Stand-ins for the tools of one environment, which note how they were called."""
    for name in names:
        tool = environment / "bin" / name
        tool.parent.mkdir(parents=True, exist_ok=True)
        tool.write_text(FAKE_TOOL.format(python=sys.executable, log=str(log)), encoding="utf-8")
        tool.chmod(0o755)


def calls(log: Path) -> list[list[str]]:
    """The calls a log holds, which are then forgotten: the tool's path and its arguments."""
    if not log.exists():
        return []
    found = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    log.unlink()
    return found


def venvpath(call: list[str]) -> str | None:
    for k, arg in enumerate(call):
        if arg == "--venvpath" and k + 1 < len(call):
            return call[k + 1]
        if arg.startswith("--venvpath="):
            return arg.partition("=")[2]
    return None


@pytest.mark.parametrize("spelled", ["absolute", "relative"])
def test_the_checks_use_the_environment_uv_is_pointed_at(
    repo: Repo, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, spelled: str
) -> None:
    """ruff and pyright come from that environment, and pyright is told where it is; else they come from .venv."""
    monkeypatch.delenv(VARIABLE, raising=False)
    outside, checkout = tmp_path / "container" / ".venv", repo.root / ".venv"
    outside_log, checkout_log = tmp_path / "outside.log", tmp_path / "checkout.log"
    fake_tools(outside, outside_log, "ruff", "pyright")
    fake_tools(checkout, checkout_log, "ruff", "pyright")
    repo.write("pkg/double.py", SOURCE)
    named = str(outside) if spelled == "absolute" else "../container/.venv"  # relative to the workspace root

    repo.hook("checks.py", {}, "fast", QA_BUILDER_SKIP_TOOLS="", UV_PROJECT_ENVIRONMENT=named)

    used = calls(outside_log)
    assert [(Path(c[0]).name, c[1]) for c in used if Path(c[0]).name == "ruff"] == [
        ("ruff", "format"),
        ("ruff", "check"),
    ], repo.stdout
    pyright = [c for c in used if Path(c[0]).name == "pyright"]
    assert len(pyright) == 1, repo.stdout
    assert "pkg/double.py" in pyright[0]
    folder = venvpath(pyright[0])
    assert folder, f"pyright got no --venvpath: {pyright[0]}"
    assert (repo.root / folder).resolve() == outside.parent.resolve()
    assert calls(checkout_log) == [], "the host's tools ran"

    repo.hook("checks.py", {}, "fast", QA_BUILDER_SKIP_TOOLS="")

    plain = calls(checkout_log)
    assert [Path(c[0]).name for c in plain] == ["ruff", "ruff", "pyright"], repo.stdout
    assert venvpath(plain[-1]) is None
    assert calls(outside_log) == []


def test_formatting_after_an_edit_uses_the_environment_uv_is_pointed_at(
    repo: Repo, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The hook formats with that environment's ruff, and without the variable with the checkout's."""
    monkeypatch.delenv(VARIABLE, raising=False)
    outside, checkout = tmp_path / "container" / ".venv", repo.root / ".venv"
    outside_log, checkout_log = tmp_path / "outside.log", tmp_path / "checkout.log"
    fake_tools(outside, outside_log, "ruff")
    fake_tools(checkout, checkout_log, "ruff")
    repo.write("pkg/double.py", SOURCE)
    event = {"hook_event_name": "PostToolUse", "tool_input": {"file_path": str(repo.root / "pkg/double.py")}}

    repo.hook("format_after_edit.py", event, UV_PROJECT_ENVIRONMENT=str(outside))

    assert [c[1] for c in calls(outside_log)] == ["format", "check"]
    assert calls(checkout_log) == [], "the host's ruff ran"

    repo.hook("format_after_edit.py", event)

    assert [c[1] for c in calls(checkout_log)] == ["format", "check"]
    assert calls(outside_log) == []
