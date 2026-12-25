"""edit_guard: approvals, scope, guardrails, the test-writer's boundaries and section 8 bans."""

from __future__ import annotations

import json
from pathlib import Path

from conftest import TEST, Repo, decision

CODE = "def add(a, b):\n    return a + b\n"


def approved(repo: Repo) -> Repo:
    repo.prompt("/implement-task P1-01")
    repo.plan()
    repo.prompt("approve P1-01")
    return repo


def test_no_active_task_asks(repo: Repo) -> None:
    assert decision(repo.edit("pkg/calc.py", CODE)) == "ask"


def test_code_waits_for_an_approved_plan(repo: Repo) -> None:
    repo.prompt("/implement-task P1-01")
    assert decision(repo.edit("pkg/calc.py", CODE)) == "deny"
    repo.plan()
    assert decision(repo.edit("pkg/calc.py", CODE)) == "deny"  # written, not approved
    repo.prompt("approve P1-01")
    assert decision(repo.edit("pkg/calc.py", CODE)) is None


def test_editing_the_plan_voids_the_approval(repo: Repo) -> None:
    approved(repo)
    repo.plan("A different plan.")  # placeholder already replaced, so rewrite the section
    text = repo.read("docs/progress/tasks/P1-01.md").replace("Change pkg/calc.py only", "Also rewrite qakit")
    repo.write("docs/progress/tasks/P1-01.md", text)
    assert decision(repo.edit("pkg/calc.py", CODE)) == "deny"


def test_widening_files_voids_the_approval(repo: Repo) -> None:
    approved(repo)
    text = repo.read("docs/progress/tasks/P1-01.md").replace('files: ["pkg/**"]', 'files: ["pkg/**", "other/**"]')
    repo.write("docs/progress/tasks/P1-01.md", text)
    assert decision(repo.edit("pkg/calc.py", CODE)) == "deny"


def test_claude_cannot_mark_its_own_plan_approved(repo: Repo) -> None:
    repo.prompt("/implement-task P1-01")
    repo.plan()
    text = repo.read("docs/progress/tasks/P1-01.md").replace("status: todo", "status: approved")
    assert decision(repo.edit("docs/progress/tasks/P1-01.md", text)) == "deny"
    repo.prompt("approve P1-01")
    assert decision(repo.edit("docs/progress/tasks/P1-01.md", text)) is None


def test_outside_the_task_files_asks(repo: Repo) -> None:
    approved(repo)
    assert decision(repo.edit("other/module.py", CODE)) == "ask"


def test_guardrails_ask(repo: Repo) -> None:
    approved(repo)
    assert decision(repo.edit("CLAUDE.md", "# weaker rules\n")) == "ask"
    assert decision(repo.edit(".claude/hooks/policy.toml", "")) == "ask"


def test_green_tables_in_pyproject_ask(repo: Repo) -> None:
    approved(repo)
    repo.write("pyproject.toml", '[project]\nname = "x"\n\n[tool.ruff]\nline-length = 100\n')
    assert (
        decision(
            repo.edit(
                "pyproject.toml",
                '[project]\nname = "x"\n\n[tool.ruff]\nline-length = 200\n',
            )
        )
        == "ask"
    )
    text = repo.read("docs/progress/tasks/P1-01.md").replace('files: ["pkg/**"]', 'files: ["pkg/**", "pyproject.toml"]')
    repo.write("docs/progress/tasks/P1-01.md", text)
    repo.prompt("approve P1-01")
    assert (
        decision(
            repo.edit(
                "pyproject.toml",
                '[project]\nname = "y"\n\n[tool.ruff]\nline-length = 100\n',
            )
        )
        is None
    )


def test_pytest_configuration_files_ask(repo: Repo) -> None:
    """pytest reads the configuration file nearest the tests, so each one defines green (ADR 0024)."""
    approved(repo)
    for path in ("framework_tests/pytest.ini", "tests/api/pytest.ini", "tests/.pytest.ini", "tox.ini", "pkg/setup.cfg"):
        assert decision(repo.edit(path, "[pytest]\naddopts = -p no:qakit\n")) == "ask", path
    assert decision(repo.edit("tests/api/pytest.ini", "[pytest]\n", agent="test-writer")) == "ask"
    # A pyproject.toml below the root defines green only through its pytest table.
    repo.write("pkg/pyproject.toml", '[project]\nname = "pkg"\ndependencies = []\n')
    assert decision(repo.edit("pkg/pyproject.toml", '[project]\nname = "pkg"\ndependencies = ["httpx"]\n')) is None
    nested = '[project]\nname = "pkg"\ndependencies = []\n\n[tool.pytest]\naddopts = ["-p", "no:qakit"]\n'
    assert decision(repo.edit("pkg/pyproject.toml", nested)) == "ask"
    assert decision(repo.edit("tests/pyproject.toml", "[tool.pytest]\nstrict = false\n")) == "ask"


def test_reviewers_never_edit(repo: Repo) -> None:
    approved(repo)
    assert decision(repo.edit("pkg/calc.py", CODE, agent="code-reviewer")) == "deny"


def test_test_writer_writes_only_tests(repo: Repo) -> None:
    approved(repo)
    assert decision(repo.edit("tests/test_calc.py", TEST, agent="test-writer")) is None
    assert decision(repo.edit("pkg/calc.py", CODE, agent="test-writer")) == "deny"


def test_main_session_cannot_edit_the_test_writers_tests(repo: Repo) -> None:
    approved(repo)
    repo.write("tests/test_calc.py", TEST)
    repo.subagent(
        "test-writer",
        {
            "verdict": "pass",
            "summary": "Wrote one test.",
            "findings": [],
            "tests": ["tests/test_calc.py::test_add"],
        },
    )
    assert decision(repo.edit("tests/test_calc.py", TEST.replace("== 5", "== 0"))) == "deny"
    assert decision(repo.edit("tests/test_calc.py", TEST, agent="test-writer")) is None


def test_section_8_bans_in_tests(repo: Repo) -> None:
    approved(repo)
    for line in (
        "time.sleep(2)",
        "page.wait_for_timeout(500)",
        "page.locator('//div[1]')",
        "@pytest.mark.skip(reason='flaky')",
        "@pytest.mark.order(2)",
    ):
        assert decision(repo.edit("tests/test_new.py", f"import time\n{line}\n")) == "deny", line
    assert (
        decision(
            repo.edit(
                "tests/test_new.py",
                "@pytest.mark.skip(reason='BUG-123 broken upstream')\n",
            )
        )
        is None
    )


def test_approval_records_the_plan(repo: Repo) -> None:
    approved(repo)
    record = json.loads((repo.root / ".claude/state/approvals/P1-01.json").read_text())
    assert record["task"] == "P1-01"
    assert record["basis"]


def scratch_write(repo: Repo, path: Path) -> dict[str, object]:
    return repo.hook(
        "edit_guard.py",
        {
            "hook_event_name": "PreToolUse",
            "tool_name": "Write",
            "tool_input": {"file_path": str(path), "content": "print('probe')\n"},
        },
    )


def test_scratch_files_in_the_temp_folder_need_no_approval(repo: Repo) -> None:
    """Before approval Claude may try things out in the temp folder, as Bash already could."""
    repo.prompt("/implement-task P1-01")
    outside = repo.root.parent / "scratch" / "probe.py"  # pytest's tmp_path, outside the repository
    assert decision(scratch_write(repo, outside)) is None
    assert decision(repo.edit("pkg/calc.py", CODE)) == "deny"  # the repository still waits
    assert decision(scratch_write(repo, Path.home() / ".bashrc")) == "deny"
