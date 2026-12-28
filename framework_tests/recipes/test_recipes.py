"""P0-11: the product recipes in the justfile (sections 0, 6 and 14). This file ships with generated projects.

The tests read `just --list`, `just --dry-run` and `just --dump`, or run `just test` with a stand-in `uv` first on PATH.
Nothing starts the real checks, and no test needs the network.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]

# Inherited variables that would change what a recipe does, besides just's own JUST_* settings.
INHERITED = ("UV_PROJECT_ENVIRONMENT", "QA_TEMPLATE_DEVCONTAINER")

LOCK_CHECK = "uv lock --check"
FRAMEWORK_TESTS = "uv run --all-packages pytest framework_tests -q"

STAND_IN_UV = """\
#!/usr/bin/env python3
import json
import os
import sys

with open(os.environ["STAND_IN_UV_CALLS"], "a", encoding="utf-8") as calls:
    calls.write(json.dumps(sys.argv[1:]) + "\\n")
"""


def _env(**extra: str) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("JUST_") and k not in INHERITED}
    env.update(extra)
    return env


def _just(*args: str, env: dict[str, str] | None = None, cwd: Path = REPO_ROOT) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        ["just", *args],
        cwd=cwd,
        env=_env() if env is None else env,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=60,
    )
    assert result.returncode == 0, f"just {' '.join(args)} failed:\n{result.stdout}{result.stderr}"
    return result


def _dry_run(recipe: str, env: dict[str, str] | None = None, cwd: Path = REPO_ROOT) -> list[str]:
    """The commands `just <recipe>` would run, one per line, without comments."""
    printed = _just("--dry-run", recipe, env=env, cwd=cwd).stderr
    joined = re.sub(r"[ \t]*\\\n[ \t]*", " ", printed)
    return [line.strip() for line in joined.splitlines() if line.strip() and not line.strip().startswith("#")]


@dataclass
class Recipe:
    name: str
    attributes: set[str]
    body: list[str]


def _copies(name: str) -> list[Recipe]:
    """Every recipe of this name in the text of `just --dump`, which holds the copies for every operating system.

    The JSON dump lists only the copy enabled on the system that runs the test.
    """
    found: list[Recipe] = []
    attributes: set[str] = set()
    current: Recipe | None = None
    for line in _just("--dump").stdout.splitlines():
        if current is not None and (not line or line[0].isspace()):
            if line.strip() and not line.strip().startswith("#"):
                current.body.append(line.strip())
            continue
        current = None
        if attribute := re.fullmatch(r"\[(.+)\]", line):
            attributes |= {part.strip() for part in attribute[1].split(",")}
        elif header := re.match(r"@?([A-Za-z_][\w-]*)(?: [^:]*)?:(?!=)", line):
            current = Recipe(header[1], attributes, [])
            found.append(current)
            attributes = set()
    return [recipe for recipe in found if recipe.name == name]


def _members() -> list[str]:
    """The folders of the uv workspace's members that exist."""
    project = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    patterns = project["tool"]["uv"]["workspace"]["members"]
    return sorted(
        folder.relative_to(REPO_ROOT).as_posix()
        for pattern in patterns
        for folder in REPO_ROOT.glob(pattern)
        if (folder / "pyproject.toml").is_file()
    )


def test_just_lists_the_product_recipes() -> None:
    """`just --list` shows the recipes a project is worked with."""
    listed = set(re.findall(r"^ {4}([A-Za-z_][\w-]*)", _just("--list").stdout, re.MULTILINE))

    expected = {"setup", "sync", "check", "check-product", "test", "fix", "doctor", "report"}
    assert expected - listed == set()


def test_just_sync_installs_every_workspace_package() -> None:
    """`just sync` is `uv sync` over all the workspace's packages, plugins included."""
    assert _dry_run("sync") == ["uv sync --all-packages"]


def test_just_doctor_runs_qakit_doctor() -> None:
    """`just doctor` runs the framework's own health check."""
    assert _dry_run("doctor") == ["uv run qakit doctor"]


def test_just_fix_applies_ruffs_fixes_and_then_formats() -> None:
    """`just fix` still formats when ruff is left with a finding it can't fix."""
    assert _dry_run("fix") == ["uv run ruff check --fix --exit-zero", "uv run ruff format"]


def _stand_in_uv(folder: Path) -> None:
    """Put a `uv` into the folder that only records its arguments."""
    if sys.platform == "win32":
        (folder / "stand_in.py").write_text(STAND_IN_UV, encoding="utf-8")
        (folder / "uv.cmd").write_text(f'@"{sys.executable}" "%~dp0stand_in.py" %*\n', encoding="utf-8")
    else:
        (folder / "uv").write_text(STAND_IN_UV, encoding="utf-8")
        (folder / "uv").chmod(0o755)


@pytest.mark.parametrize(
    ("args", "folders", "options"),
    [
        pytest.param([], ("tests", "tests/"), [], id="no-arguments"),
        pytest.param(["ui", "-m", "smoke"], ("tests/ui",), ["-m", "smoke"], id="type-and-options"),
        pytest.param(
            ["ui", "-m", "a or b"],
            ("tests/ui",),
            ["-m", "a or b"],
            id="argument-with-spaces",
            marks=pytest.mark.skipif(
                sys.platform == "win32", reason="PowerShell needs a second pair of quotes there (P0-11)."
            ),
        ),
        pytest.param(["-m", "smoke"], ("tests", "tests/"), ["-m", "smoke"], id="options-without-type"),
    ],
)
def test_just_test_passes_its_arguments_to_pytest(
    tmp_path: Path, args: list[str], folders: tuple[str, ...], options: list[str]
) -> None:
    """`just test` runs pytest on the folder of the test type, with every other argument kept as it was typed."""
    _stand_in_uv(tmp_path)
    calls_file = tmp_path / "calls.jsonl"
    env = _env(PATH=f"{tmp_path}{os.pathsep}{os.environ['PATH']}", STAND_IN_UV_CALLS=str(calls_file))

    _just("test", *args, env=env)

    assert calls_file.is_file(), "`just test` never ran uv"
    calls = [json.loads(line) for line in calls_file.read_text(encoding="utf-8").splitlines()]
    assert calls in [[["run", "--all-packages", "pytest", folder, *options]] for folder in folders]


def test_just_test_has_one_copy_for_unix_and_one_for_windows() -> None:
    """just refuses a justfile in which one system enables two recipes of a name, so each copy names its system."""
    copies = _copies("test")

    systems = sorted(sorted(copy.attributes & {"unix", "windows"}) for copy in copies)
    assert systems == [["unix"], ["windows"]]
    windows = next(copy for copy in copies if "windows" in copy.attributes)
    assert any(
        "uv run --all-packages pytest" in line and re.search(r"\{\{\s*args\s*\}\}", line) for line in windows.body
    ), f"the Windows copy doesn't pass the arguments to pytest: {windows.body}"


def test_just_check_product_checks_the_lock_first_and_then_runs_each_tool_once() -> None:
    """The product checks refuse a stale uv.lock before `uv run` can rewrite it, and need only uv."""
    commands = _dry_run("check-product")

    assert commands[0] == LOCK_CHECK, commands
    assert commands[-1] == FRAMEWORK_TESTS, commands
    expected = [
        LOCK_CHECK,
        "uv run ruff check",
        "uv run ruff format --check",
        "uv run lint-imports",
        "uv run deptry .",
        *(f"uv run --directory {member} deptry ." for member in _members()),
        FRAMEWORK_TESTS,
    ]
    assert {line: commands.count(line) for line in expected} == dict.fromkeys(expected, 1), commands
    for tool in ("ruff check", "ruff format", "pyright", "lint-imports"):
        assert len([c for c in commands if re.search(rf"\b{tool}\b", c)]) == 1, f"{tool} in {commands}"
    # The pyright line holds the checkout's own path, so it is read on its own by the test below.
    others = [c for c in commands if not c.startswith("uv run pyright ")]
    assert [c for c in others if re.search(r"\bpython3\b|\bbash\b|\.claude", c)] == []


@pytest.mark.parametrize(
    ("environment", "expected"),
    [
        pytest.param(None, str(REPO_ROOT), id="unset"),
        pytest.param("", str(REPO_ROOT), id="empty"),
        pytest.param("build/environments/py", str(REPO_ROOT / "build" / "environments"), id="relative"),
        pytest.param("/home/pwuser/qa-template/.venv", "/home/pwuser/qa-template", id="devcontainer"),
    ],
)
def test_just_check_product_points_pyright_at_the_folder_of_uvs_environment(
    environment: str | None, expected: str
) -> None:
    """pyright looks for the packages beside the environment uv uses, also when that is outside the checkout."""
    env = _env() if environment is None else _env(UV_PROJECT_ENVIRONMENT=environment)

    # From a folder below the root, so that a relative path has to count from the root, as it does for uv.
    commands = _dry_run("check-product", env=env, cwd=REPO_ROOT / "framework_tests")

    pyright = [shlex.split(c) for c in commands if c.startswith("uv run pyright ")]
    assert len(pyright) == 1, commands
    assert pyright[0][:-1] == ["uv", "run", "pyright", "--venvpath"], pyright[0]
    # Both joined to the checkout: on Windows that gives a path such as /home/pwuser the drive letter just gives it.
    assert os.path.normpath(REPO_ROOT / pyright[0][-1]) == os.path.normpath(REPO_ROOT / expected)


def test_just_check_runs_the_product_checks() -> None:
    """`just check` runs everything `just check-product` runs."""
    product = _dry_run("check-product")

    commands = _dry_run("check")

    assert [c for c in product if c not in commands] == []


def test_just_runs_recipes_in_powershell_on_windows() -> None:
    """Section 0: a Windows machine needs no bash to run a recipe."""
    settings = _just("--dump").stdout.splitlines()

    assert 'set windows-shell := ["powershell.exe", "-NoLogo", "-Command"]' in settings
