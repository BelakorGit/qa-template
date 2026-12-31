"""P0-12: the `check` workflows and the recipe that lints every workflow (sections 16 and 22).

This file ships with generated projects. The tests read the workflows as text, or run `just check-workflows` with uv
offline and an environment of their own, so they need no network: only the linters in uv's cache, which one
`just check-workflows` puts there. The tests of the repository's own workflows, and those that run the linters, are
skipped in a project that deleted `.github/`, which is optional (section 5).
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
CHECK = ".github/workflows/check.yml"
CHECK_WINDOWS = ".github/workflows/check-windows.yml"

ZIZMOR = "uv run --group workflow-lint zizmor --offline .github/workflows"
ACTIONLINT = "uv run --group workflow-lint actionlint -shellcheck= -pyflakes="
FRAMEWORK_TESTS = "uv run --all-packages pytest framework_tests -q"
INSTALL_JUST = "uv tool install rust-just==1.59.0"
# Outside a pull request the group holds the run's own ID, so no run waits for another.
PER_RUN = "${{ github.event_name == 'pull_request' && github.ref || github.run_id }}"
CANCEL = "cancel-in-progress: ${{ github.event_name == 'pull_request' }}"

# Each workflow passes one linter and fails the other, so the finding named below is that linter's.
UNPINNED_ACTION = """\
name: planted
on: push
permissions:
  contents: read
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: astral-sh/setup-uv@v10
"""
MISSING_JOB = """\
name: planted
on: push
permissions:
  contents: read
jobs:
  build:
    needs: absent-job
    runs-on: ubuntu-latest
    steps:
      - run: echo build
"""


def _skip_without_github() -> None:
    """A project on another CI vendor deletes `.github/`, and then there is no workflow to check."""
    if not (REPO_ROOT / ".github").is_dir():
        pytest.skip("No .github/ folder: this project runs another CI, so it has no check workflow (P0-12)")


def _workflow(relative: str) -> str:
    """A workflow without its comment lines. With `.github/` there, a missing workflow fails."""
    _skip_without_github()
    path = REPO_ROOT / relative
    assert path.is_file(), f"{relative} does not exist"
    lines = path.read_text(encoding="utf-8").splitlines()
    return "".join(f"{line}\n" for line in lines if not line.lstrip().startswith("#"))


def _block(workflow: str, key: str) -> str:
    """The indented lines under a top-level key."""
    found = re.search(rf"(?m)^{key}:[ \t]*\n((?:[ \t]+.*\n|[ \t]*\n)*)", workflow)
    assert found, f"the workflow has no {key!r} block"
    return found[1]


def _triggers(workflow: str) -> dict[str, str]:
    """Each event the workflow runs on, with what is written under it."""
    parts = re.split(r"(?m)^  (\w+):", _block(workflow, "on"))
    return dict(zip(parts[1::2], parts[2::2], strict=True))


def _steps(workflow: str) -> list[str]:
    return re.split(r"(?m)^ +- (?=(?:name|uses|run|id|if|with|env|shell):)", workflow.split("steps:\n", 1)[-1])[1:]


def _step(workflow: str, action: str) -> str:
    """The one step that uses this action."""
    found = [step for step in _steps(workflow) if re.search(rf"\buses:\s*{re.escape(action)}@", step)]
    assert len(found) == 1, f"expected one step that uses {action}, found {len(found)}"
    return found[0]


def _commands(workflow: str) -> list[str]:
    """Every command line of every `run:`, in the order the steps run them."""
    commands: list[str] = []
    block_column: int | None = None
    for line in workflow.splitlines():
        if block_column is not None:
            if not line.strip() or len(line) - len(line.lstrip()) > block_column:
                commands.extend([line.strip()] if line.strip() else [])
                continue
            block_column = None
        if found := re.match(r"( *(?:- )?)run:[ \t]*(.*?)[ \t]*$", line):
            if found[2].startswith(("|", ">")):
                block_column = len(found[1])
            else:
                commands.append(found[2])
    return commands


def _group(relative: str) -> str:
    """The workflow's concurrency group, with `github.workflow` filled in as GitHub would."""
    workflow = _workflow(relative)
    groups = re.findall(r"(?m)^ +group:[ \t]*(.+?)[ \t]*$", _block(workflow, "concurrency"))
    assert len(groups) == 1, f"{relative} has these concurrency groups: {groups}"
    name = re.search(r"(?m)^name:[ \t]*(.+?)[ \t]*$", workflow)
    return groups[0].strip("\"'").replace("${{ github.workflow }}", name[1] if name else relative)


def _env(**extra: str) -> dict[str, str]:
    """An environment with nothing inherited that changes what just, uv, git or the linters do."""
    kept = ("UV_CACHE_DIR", "UV_PYTHON_INSTALL_DIR")
    dropped = ("JUST_", "UV_", "GIT_", "ZIZMOR_")
    single = ("GH_TOKEN", "GITHUB_TOKEN", "VIRTUAL_ENV", "QA_TEMPLATE_DEVCONTAINER")
    env = {k: v for k, v in os.environ.items() if k in kept or (not k.startswith(dropped) and k not in single)}
    env.update(extra)
    return env


def _run(args: list[str], cwd: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args, cwd=cwd, env=env, capture_output=True, encoding="utf-8", errors="replace", check=False, timeout=600
    )


def _output(result: subprocess.CompletedProcess[str]) -> str:
    """Everything a command printed, without colour codes."""
    return re.sub(r"\x1b\[[0-9;]*m", "", result.stdout + result.stderr)


def _dry_run(recipe: str) -> list[str]:
    """The commands `just <recipe>` would run, one per line, without comments."""
    result = _run(["just", "--dry-run", recipe], REPO_ROOT, _env())
    assert result.returncode == 0, _output(result)
    return [line.strip() for line in result.stderr.splitlines() if line.strip() and not line.strip().startswith("#")]


@pytest.fixture(scope="module")
def lint_env(tmp_path_factory: pytest.TempPathFactory) -> Iterator[dict[str, str]]:
    """uv offline, on the checkout's project, installing into a folder apart from the environment that runs pytest.

    The linters don't need the dev group, and the environment goes again: pytest keeps the temporary folders of several
    runs, which can fill a /tmp in memory.
    """
    environment = tmp_path_factory.mktemp("workflow_lint") / ".venv"
    yield _env(UV_OFFLINE="1", UV_NO_DEV="1", UV_PROJECT=str(REPO_ROOT), UV_PROJECT_ENVIRONMENT=str(environment))
    shutil.rmtree(environment, ignore_errors=True)  # not there if no test got as far as uv


def _check_workflows(folder: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    """Run `just check-workflows` in `folder`, after making sure that uv can start both linters.

    Without that, a package missing from uv's cache would look like a finding.
    """
    recipe = _run(["just", "--dry-run", "check-workflows"], folder, env)
    assert recipe.returncode == 0, _output(recipe)
    for tool in ("zizmor", "actionlint"):
        probe = _run(["uv", "run", "--group", "workflow-lint", tool, "--version"], folder, env)
        assert probe.returncode == 0, f"uv can't start {tool}: run `just check-workflows` once first\n{_output(probe)}"
    return _run(["just", "check-workflows"], folder, env)


def _project(folder: Path) -> Path:
    """A repository that holds a copy of the justfile."""
    folder.mkdir()
    shutil.copy2(REPO_ROOT / "justfile", folder / "justfile")
    result = _run(["git", "init", "-q"], folder, _env())
    assert result.returncode == 0, _output(result)
    return folder


def test_check_workflows_lints_with_zizmor_offline_and_actionlint_without_helpers() -> None:
    """CI and every machine check the same things: no online audit, and no shellcheck or pyflakes that happens to be
    installed.
    """
    _skip_without_github()

    assert _dry_run("check-workflows") == [ZIZMOR, ACTIONLINT]


def test_check_product_lints_the_workflows_after_deptry_and_before_the_framework_tests() -> None:
    """`just check` lints the workflows on every system, still after the lock check and before the slow tests."""
    _skip_without_github()

    commands = _dry_run("check-product")

    lint = [k for k, command in enumerate(commands) if re.search(r"\bcheck-workflows\b|\bzizmor\b", command)]
    assert lint, f"check-product doesn't lint the workflows: {commands}"
    assert max(k for k, command in enumerate(commands) if "deptry" in command) < lint[0], commands
    assert commands[0] == "uv lock --check", commands
    assert commands[-1] == FRAMEWORK_TESTS, commands


def test_check_workflows_passes_on_the_repositorys_workflows(lint_env: dict[str, str]) -> None:
    """zizmor and actionlint report nothing for the workflows here, the two check workflows included."""
    for relative in (CHECK, CHECK_WINDOWS):
        _workflow(relative)

    result = _check_workflows(REPO_ROOT, lint_env)

    assert result.returncode == 0, _output(result)


@pytest.mark.parametrize(
    ("workflow", "finding"),
    [
        pytest.param(UNPINNED_ACTION, ("unpinned-uses",), id="unpinned-action"),
        pytest.param(MISSING_JOB, ("job-needs", "absent-job"), id="needs-a-missing-job"),
    ],
)
def test_check_workflows_fails_on_a_finding(
    tmp_path: Path, lint_env: dict[str, str], workflow: str, finding: tuple[str, ...]
) -> None:
    """An action that isn't pinned stops the recipe (zizmor), and so does a job that needs a job that doesn't exist
    (actionlint).
    """
    # Without `.github/` the recipe runs no linter, so nothing ever puts them in uv's cache.
    _skip_without_github()
    project = _project(tmp_path / "project")
    (project / ".github" / "workflows").mkdir(parents=True)
    (project / ".github" / "workflows" / "planted.yml").write_text(workflow, encoding="utf-8", newline="\n")

    result = _check_workflows(project, lint_env)

    output = _output(result)
    assert result.returncode != 0, output
    assert [name for name in finding if name not in output] == [], output


def test_check_workflows_only_says_so_in_a_project_without_workflows(tmp_path: Path, lint_env: dict[str, str]) -> None:
    """`.github/` is optional: without workflows the recipe prints a line and passes, so `just check` stays green."""
    project = _project(tmp_path / "project")

    result = _run(["just", "check-workflows"], project, lint_env)

    assert result.returncode == 0, _output(result)
    assert result.stdout.strip(), "the recipe says nothing about the workflows it did not find"


def test_check_runs_on_every_pull_request_and_on_main() -> None:
    """Every pull request is checked, whatever it changes, and so is every push to main."""
    triggers = _triggers(_workflow(CHECK))

    assert set(triggers) == {"pull_request", "push"}
    assert triggers["pull_request"].strip() in ("", "{}"), "a filter would leave some pull requests unchecked"
    assert re.fullmatch(r"\s*branches:\s*(\[\s*main\s*\]|- main)\s*", triggers["push"]), triggers["push"]


def test_check_sets_up_a_fresh_machine_and_runs_every_check_and_the_history_scan() -> None:
    """On Ubuntu, with the pinned tools and the whole history: lock check before setup, which could rewrite the lock,
    then `just check` and the history scan.
    """
    workflow = _workflow(CHECK)

    assert re.search(r"(?m)^\s+runs-on: ubuntu-latest\s*$", workflow)
    assert re.search(r"(?m)^\s+fetch-depth: 0\b", _step(workflow, "actions/checkout"))
    assert re.search(r"(?m)^\s+version: [\"']?0\.13\.13\b", _step(workflow, "astral-sh/setup-uv"))
    assert re.search(r"(?m)^\s+node-version: [\"']?24\b", _step(workflow, "actions/setup-node"))
    commands = _commands(workflow)
    expected = ["uv lock --check", "just setup", "just check", "just scan-history"]
    assert [c for c in commands if c in expected] == expected, commands
    assert INSTALL_JUST in commands, commands
    assert commands.index(INSTALL_JUST) < commands.index("just setup"), commands


def test_check_scans_the_history_even_when_just_check_fails() -> None:
    """A red `just check` must not skip the scan for secrets, which runs unless someone cancels the run."""
    steps = [step for step in _steps(_workflow(CHECK)) if "just scan-history" in _commands(step)]

    assert len(steps) == 1, f"expected one step that runs `just scan-history`, found {len(steps)}"
    condition = r"(?m)^\s*if:[ \t]*([\"']?)\$\{\{[ \t]*!cancelled\(\)[ \t]*\}\}\1[ \t]*$"
    assert re.search(condition, steps[0]), steps[0]


def test_the_windows_check_runs_weekly_on_demand_and_when_its_own_file_changes() -> None:
    """A schedule with one day of the week, a button, and pull requests that touch the workflow itself."""
    triggers = _triggers(_workflow(CHECK_WINDOWS))

    assert set(triggers) == {"schedule", "workflow_dispatch", "pull_request"}
    crons = re.findall(r"- cron:\s*[\"']([^\"']+)[\"']", triggers["schedule"])
    assert len(crons) == 1, triggers["schedule"]
    assert re.fullmatch(r"\d{1,2} \d{1,2} \* \* ([0-7]|SUN|MON|TUE|WED|THU|FRI|SAT)", crons[0]), "not weekly"
    paths = triggers["pull_request"]
    assert re.match(r"\s*paths:", paths), paths
    assert re.findall(r"[\w.*]*(?:/[\w.*-]+)+", paths) == [CHECK_WINDOWS], paths


def test_the_windows_check_sets_up_without_the_builder_kit_and_runs_just_check() -> None:
    """On Windows, `just setup`'s steps one by one without the kit's last one, then `just check`, with no forced
    UTF-8 that would hide the encoding errors a person on Windows gets.
    """
    workflow = _workflow(CHECK_WINDOWS)

    assert re.search(r"(?m)^\s+runs-on: windows-latest\s*$", workflow)
    assert re.search(r"(?m)^\s+version: [\"']?0\.13\.13\b", _step(workflow, "astral-sh/setup-uv"))
    assert re.search(r"(?m)^\s+node-version: [\"']?24\b", _step(workflow, "actions/setup-node"))
    commands = _commands(workflow)
    expected = [
        "uv lock --check --refresh",
        "uv sync",
        "npm ci --ignore-scripts",
        "uv run --no-sync python tools/gitleaks.py install",
        "just check",
    ]
    assert [c for c in commands if c in expected] == expected, commands
    assert INSTALL_JUST in commands, commands
    assert commands.index(INSTALL_JUST) < commands.index("just check"), commands
    assert "just setup" not in commands
    assert "PYTHONUTF8" not in workflow


@pytest.mark.parametrize("relative", [CHECK, CHECK_WINDOWS], ids=["check", "check-windows"])
def test_a_check_workflow_pins_its_actions_and_can_only_read(relative: str) -> None:
    """Section 16: actions pinned by full SHA, read-only rights, no token left by the checkout, and a time limit."""
    workflow = _workflow(relative)

    used = re.findall(r"\buses:\s*(\S+)", workflow)

    assert used, "the workflow checks nothing out"
    assert [u for u in used if not re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", u)] == []
    assert re.search(r"(?m)^\s+persist-credentials: false\b", _step(workflow, "actions/checkout"))
    assert _block(workflow, "permissions").split() == ["contents:", "read"]
    assert not re.search(r":\s*write\b|\bwrite-all\b", workflow)
    assert re.search(r"(?m)^\s+timeout-minutes: \d+", workflow)


@pytest.mark.parametrize("relative", [CHECK, CHECK_WINDOWS], ids=["check", "check-windows"])
def test_only_a_superseded_pull_request_run_of_a_check_workflow_is_cancelled(relative: str) -> None:
    """A new push cancels the pull request's previous run; every other run has a group of its own and is kept."""
    group = _group(relative)

    assert re.fullmatch(r".+-" + re.escape(PER_RUN), group), group
    assert CANCEL in _block(_workflow(relative), "concurrency")


def test_the_check_workflows_share_no_concurrency_group() -> None:
    """All workflows of a repository share their groups, so two with one name would cancel each other."""
    assert _group(CHECK) != _group(CHECK_WINDOWS)
