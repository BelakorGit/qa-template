"""P0-12: claude-config.yml, the workflow that checks the builder kit (sections 16 and 22).

It exists in the template repository only, so Copier leaves this test file out of generated projects, like the
workflow itself. The tests read files and need no network.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CLAUDE_CONFIG = ".github/workflows/claude-config.yml"
CHECK_WORKFLOWS = (".github/workflows/check.yml", ".github/workflows/check-windows.yml")

# Outside a pull request the group holds the run's own ID, so no run waits for another.
PER_RUN = "${{ github.event_name == 'pull_request' && github.ref || github.run_id }}"
CANCEL = "cancel-in-progress: ${{ github.event_name == 'pull_request' }}"


def _workflow(relative: str) -> str:
    """A workflow without its comment lines."""
    path = REPO_ROOT / relative
    assert path.is_file(), f"{relative} does not exist"
    lines = path.read_text(encoding="utf-8").splitlines()
    return "".join(f"{line}\n" for line in lines if not line.lstrip().startswith("#"))


def _group(relative: str) -> str:
    """The workflow's concurrency group, with `github.workflow` filled in as GitHub would."""
    workflow = _workflow(relative)
    groups = re.findall(r"(?m)^ +group:[ \t]*(.+?)[ \t]*$", workflow)
    assert len(groups) == 1, f"{relative} has these concurrency groups: {groups}"
    name = re.search(r"(?m)^name:[ \t]*(.+?)[ \t]*$", workflow)
    return groups[0].strip("\"'").replace("${{ github.workflow }}", name[1] if name else relative)


def test_claude_config_keeps_every_run_on_main() -> None:
    """In a shared group GitHub drops a waiting run on main for a newer one, so each run there gets its own."""
    assert _group(CLAUDE_CONFIG) == f"claude-config-{PER_RUN}"
    assert CANCEL in _workflow(CLAUDE_CONFIG)


def test_claude_config_shares_no_concurrency_group_with_the_check_workflows() -> None:
    """All workflows of a repository share their groups, so two with one name would cancel each other."""
    groups = [_group(relative) for relative in (CLAUDE_CONFIG, *CHECK_WORKFLOWS)]

    assert len(set(groups)) == len(groups), groups


def test_claude_config_installs_the_same_uv_as_the_check_workflow() -> None:
    """Without a version, setup-uv takes the newest uv, and the kit is checked with one nobody chose."""
    steps = re.split(r"(?m)^ +- (?=(?:name|uses|run):)", _workflow(CLAUDE_CONFIG))

    setup = [step for step in steps if re.search(r"\buses:\s*astral-sh/setup-uv@", step)]

    assert len(setup) == 1, "expected one step that installs uv"
    assert re.search(r"(?m)^\s+version: [\"']?0\.13\.13\b", setup[0]), f"setup-uv names no version:\n{setup[0]}"
