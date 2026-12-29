"""P0-11: the builder kit's side of the recipes, CLAUDE.md, AGENTS.md's builder-only block and claude-config.yml.

These files exist in the template repository only, so Copier leaves this test file out of generated projects. The tests
read files and what `just` prints; nothing starts the real checks.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]

# Inherited variables that would change what a recipe does, besides just's own JUST_* settings.
INHERITED = ("UV_PROJECT_ENVIRONMENT", "QA_TEMPLATE_DEVCONTAINER")

FRAMEWORK_TESTS = "uv run --all-packages pytest framework_tests -q"
HOOK_TESTS = "uv run pytest .claude/hooks/tests -q -p no:cacheprovider"
CONFIG_CHECK = "python3 .claude/hooks/checks.py config"
FULL_CHECK = "python3 .claude/hooks/checks.py full"

BLOCK_START = "<!-- builder-only:start"
BLOCK_END = "<!-- builder-only:end -->"


def _just(*args: str) -> subprocess.CompletedProcess[str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("JUST_") and k not in INHERITED}
    result = subprocess.run(
        ["just", *args],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=60,
    )
    assert result.returncode == 0, f"just {' '.join(args)} failed:\n{result.stdout}{result.stderr}"
    return result


def _listed() -> set[str]:
    """The recipe names `just --list` shows."""
    return set(re.findall(r"^ {4}([A-Za-z_][\w-]*)", _just("--list").stdout, re.MULTILINE))


def _dry_run(recipe: str) -> list[str]:
    """The commands `just <recipe>` would run, one per line, without comments."""
    printed = _just("--dry-run", recipe).stderr
    joined = re.sub(r"[ \t]*\\\n[ \t]*", " ", printed)
    return [line.strip() for line in joined.splitlines() if line.strip() and not line.strip().startswith("#")]


@dataclass
class Recipe:
    name: str
    attributes: set[str]
    dependencies: list[str]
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
        elif header := re.match(r"@?([A-Za-z_][\w-]*)(?: [^:]*)?:(?!=)(.*)$", line):
            current = Recipe(header[1], attributes, header[2].split(), [])
            found.append(current)
            attributes = set()
    return [recipe for recipe in found if recipe.name == name]


def _read(relative: str) -> str:
    return (REPO_ROOT / relative).read_text(encoding="utf-8")


def _agents_parts() -> tuple[str, str]:
    """AGENTS.md as (the text a generated project keeps, the builder-only block)."""
    text = _read("AGENTS.md")
    assert text.count("builder-only:start") == 1, "expected one start marker"
    assert text.count("builder-only:end") == 1, "expected one end marker"
    lines = text.splitlines()
    starts = [k for k, line in enumerate(lines) if line.startswith(BLOCK_START) and line.rstrip().endswith("-->")]
    ends = [k for k, line in enumerate(lines) if line.rstrip() == BLOCK_END]
    assert len(starts) == 1, "the start marker is not a comment on a line of its own"
    assert len(ends) == 1, "the end marker is not on a line of its own"
    assert starts[0] < ends[0], "the block ends before it starts"
    outside = lines[: starts[0]] + lines[ends[0] + 1 :]
    return "\n".join(outside), "\n".join(lines[starts[0] : ends[0] + 1])


def _section(text: str, title: str) -> str:
    """The text under the first heading that holds `title`, up to the next heading of the same or a higher level."""
    body: list[str] = []
    level = 0
    fenced = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
        heading = None if fenced else re.match(r"(#{1,6})\s+(.*)", line)
        if level:
            if heading and len(heading[1]) <= level:
                break
            body.append(line)
        elif heading and re.search(title, heading[2], re.IGNORECASE):
            level = len(heading[1])
    assert level, f"AGENTS.md has no heading about {title!r} outside the builder-only block"
    return "\n".join(body)


def test_just_lists_the_builder_recipes() -> None:
    """`just --list` shows the builder kit's recipes, with one that runs the kit's checks alone."""
    listed = _listed()

    assert {"check", "check-fast", "verify", "hooks-test", "check-kit"} - listed == set()


@pytest.mark.skipif(sys.platform == "win32", reason="The builder kit doesn't run on Windows (section 23).")
def test_just_check_runs_the_product_checks_and_then_the_kits() -> None:
    """`just check` runs what CI runs: the product checks, the hook tests and the kit's config check, each tool once."""
    commands = _dry_run("check")

    pytest_runs = [c for c in commands if re.search(r"\bpytest\b", c)]
    assert pytest_runs == [FRAMEWORK_TESTS, HOOK_TESTS], "the two pytest configurations need a command each"
    assert commands.count(CONFIG_CHECK) == 1, commands
    assert commands[-1] == CONFIG_CHECK, commands
    for tool in (r"ruff check", r"ruff format", r"pyright", r"lint-imports"):
        assert len([c for c in commands if re.search(rf"\b{tool}\b", c)]) == 1, f"{tool} in {commands}"
    assert [c for c in commands if re.search(r"checks\.py\s+full", c)] == []


def test_check_has_a_windows_copy_that_runs_only_the_product_checks() -> None:
    """The kit doesn't run on Windows, so `just check` there depends on check-product and does nothing else.

    Both copies name their system: just refuses a justfile in which one system enables two recipes of a name.
    """
    copies = _copies("check")

    systems = sorted(sorted(copy.attributes & {"unix", "windows"}) for copy in copies)
    assert systems == [["unix"], ["windows"]]
    windows = next(copy for copy in copies if "windows" in copy.attributes)
    assert windows.dependencies == ["check-product"]
    assert windows.body == []
    unix = next(copy for copy in copies if "unix" in copy.attributes)
    assert unix.dependencies == ["check-product", "hooks-test"]


def test_just_check_kit_runs_the_hook_tests_the_config_check_and_the_full_check() -> None:
    """`just check-kit` checks the builder kit alone."""
    assert _dry_run("check-kit") == [HOOK_TESTS, CONFIG_CHECK, FULL_CHECK]


def test_the_claude_config_workflow_runs_check_kit() -> None:
    """The kit's workflow runs the kit's checks, not the whole `just check`, and is otherwise set up as before."""
    workflow = _read(".github/workflows/claude-config.yml")
    code = "\n".join(line for line in workflow.splitlines() if not line.lstrip().startswith("#"))

    assert re.search(r"^\s*(- )?run:\s*just check-kit\s*$", code, re.MULTILINE), "no step runs `just check-kit`"
    assert not re.search(r"\bjust check(?![\w-])", code), "a step still runs `just check`"
    assert re.search(r"^ {2}builder-kit:\s*$", code, re.MULTILINE)
    assert re.search(r"^permissions:\n {2}contents: read\n(?! )", code, re.MULTILINE)
    # Only the group's prefix: P0-12 gives each run on main a group of its own.
    assert re.search(r"^concurrency:\n {2}group: claude-config-", code, re.MULTILINE)
    assert "cancel-in-progress: ${{ github.event_name == 'pull_request' }}" in code


def test_claude_md_is_short_imports_agents_md_and_names_check_kit() -> None:
    """CLAUDE.md stays under 200 lines, still imports AGENTS.md and says what `just check-kit` is for."""
    lines = _read("CLAUDE.md").splitlines()

    assert len(lines) < 200
    assert "@AGENTS.md" in lines
    text = "\n".join(lines)
    assert re.search(r"\bjust check(?![\w-])", text)
    assert re.search(r"\bjust check-kit\b", text)


def test_agents_md_keeps_everything_about_the_builder_kit_inside_its_block() -> None:
    """Copier strips the builder-only block, so the rest of AGENTS.md names nothing a generated project lacks."""
    outside, block = _agents_parts()

    for command in ("check-fast", "verify", "verify red", "check-kit", "hooks-test"):
        assert re.search(rf"\bjust {command}\b", block), f"the block doesn't name `just {command}`"
    assert "docs/blueprint" in block
    for name in (".claude", "docs/blueprint", "docs/progress", "check-fast", "check-kit", "hooks-test"):
        assert name not in outside, f"{name} is named outside the builder-only block"
    assert not re.search(r"\bjust (verify|blueprint-sync)\b|`verify`", outside)
    assert not re.search(r"§|\bsections? \d", outside, re.IGNORECASE), "a generated project has no blueprint"


def test_agents_md_teaches_commands_conventions_definition_of_done_and_bans() -> None:
    """Section 17: an agent in a generated project learns from AGENTS.md how to work and what never to write."""
    outside, _ = _agents_parts()

    commands = _section(outside, "command")
    for name in ("setup", "sync", "check", "test", "fix", "report", "doctor"):
        assert re.search(rf"\bjust {name}(?![\w-])", commands), f"the commands don't name `just {name}`"
    named = set(re.findall(r"(?:`|^\s*(?:\$\s*)?)just ([a-z][\w-]*)", outside, re.MULTILINE))
    assert named - _listed() == set(), "AGENTS.md names recipes that don't exist"

    conventions = _section(outside, "convention").lower()
    for term in ("page object", "flow", "service object", "assert", "api", "locator", "setting"):
        assert term in conventions, f"the conventions say nothing about {term!r}"

    done = _section(outside, "definition of done").lower()
    assert re.search(r"\bjust check(?![\w-])", done)
    assert re.search(r"\b(three|3) times\b", done)
    assert "secret" in done

    banned = _section(outside, "banned").lower()
    for term in ("time.sleep", "wait_for_timeout", "xpath", "expect"):
        assert term in banned, f"the banned patterns say nothing about {term!r}"
