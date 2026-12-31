"""A skipped test proves nothing, wherever the skip comes from.

The red run counted a skipped test as red, and the gate's count saw only the skips written in the test itself.
So a test that skips without the code and passes with it, or one that a fixture or a conftest.py hook skips once
the code exists, got through. Now `just verify` compares each test's outcome with the red run's, and the count
also sees the skip a test gets from a helper, a fixture or a marker kept in a variable of its module.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from conftest import PASS, TEST, Repo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from _lib import changed_since_red, test_signature, weakened

CODE = "def add(a, b):\n    return a + b\n"

SKIPS_WITHOUT_THE_CODE = """import importlib.util

import pytest

needs_v2 = pytest.mark.skipif(importlib.util.find_spec("pkg.calc_v2") is None, reason="no calc_v2 yet")


@needs_v2
def test_add():
    from pkg.calc_v2 import add

    assert add(2, 3) == 5
"""

SKIP_EVERY_TEST = """import pytest


def pytest_collection_modifyitems(items):
    for item in items:
        item.add_marker(pytest.mark.skip(reason="later"))
"""

SKIPPED_IN_BOTH = """import pytest


def test_add():
    from pkg.calc import add

    assert add(2, 3) == 5


@pytest.mark.skipif(True, reason="needs a tool this machine lacks")
def test_with_the_tool():
    assert False
"""


def start(repo: Repo) -> None:
    repo.prompt("/implement-task P1-01")
    repo.plan()
    repo.prompt("approve P1-01")


def run_verify(repo: Repo, mode: str) -> tuple[dict[str, Any], str]:
    """`just verify <mode>` as the recipe runs it, then record.py on its output: the result and what it printed."""
    repo.hook("checks.py", {}, "verify", mode)
    printed = repo.stdout
    repo.hook(
        "record.py",
        {
            "hook_event_name": "PostToolUse",
            "tool_name": "Bash",
            "tool_input": {"command": f"just verify {mode}"},
            "tool_response": {"stdout": printed},
        },
    )
    line = next(ln for ln in reversed(printed.splitlines()) if ln.startswith("VERIFY-RESULT "))
    return json.loads(line.removeprefix("VERIFY-RESULT ")), printed


def test_a_test_that_skips_without_the_code_never_proves_it(repo: Repo) -> None:
    """Since the phase 0 gate the red run refuses it at once: a red run in which every new test skipped passed."""
    start(repo)
    repo.write("tests/test_calc.py", SKIPS_WITHOUT_THE_CODE)
    repo.subagent("test-writer", PASS)
    red, printed = run_verify(repo, "red")
    assert red["status"] == "fail", printed
    assert [name.rsplit("::", 1)[-1] for name in red["skipped"]] == ["test_add"]
    assert "were skipped, so this run didn't see them fail" in printed
    assert not (repo.root / ".claude/state/red/P1-01.json").exists()


def test_a_red_run_from_before_this_rule_still_catches_the_skip_once_the_code_exists(repo: Repo) -> None:
    """A red run stored before the red run refused skips: the green run still compares the outcomes."""
    start(repo)
    repo.write("tests/test_calc.py", SKIPS_WITHOUT_THE_CODE)
    repo.subagent("test-writer", PASS)
    run_verify(repo, "red")
    snap = json.loads((repo.root / ".claude/state/snapshots/P1-01.json").read_text())
    red = {"mode": "red", "status": "pass", "task": "P1-01", "snapshot": snap["id"], "failed": [], "tests": {}}
    red["skipped"] = ["tests.test_calc::test_add"]
    (repo.root / ".claude/state/red").mkdir(parents=True, exist_ok=True)
    (repo.root / ".claude/state/red/P1-01.json").write_text(json.dumps(red))
    repo.write("pkg/calc_v2.py", CODE)
    green, printed = run_verify(repo, "green")
    assert green["status"] == "fail"
    assert "test_add was skipped in the red run and passes now" in printed


def test_a_test_a_conftest_hook_skips_once_the_code_exists_is_refused(repo: Repo) -> None:
    """A conftest.py hook, a fixture or a plugin can skip a test without touching the test's file."""
    start(repo)
    repo.write("tests/test_calc.py", TEST)
    repo.subagent("test-writer", PASS)
    red, printed = run_verify(repo, "red")
    assert red["status"] == "pass", printed
    assert red["skipped"] == []
    repo.write("pkg/calc.py", CODE)
    repo.write("tests/conftest.py", SKIP_EVERY_TEST)
    green, printed = run_verify(repo, "green")
    assert green["status"] == "fail"
    assert "test_add failed in the red run and is skipped now" in printed


ACCEPTED = (
    "Change pkg/calc.py only; tests/test_calc.py proves it. `tests/test_calc.py::test_with_the_tool` skips on this "
    "machine, which lacks the tool (P1-01)."
)


def test_a_test_skipped_in_the_red_run_needs_the_plan_to_accept_the_skip(repo: Repo) -> None:
    """The phase 0 gate: a red run in which a new test skipped passed, and the green run took a test skipped in both,
    which no run saw fail. Now the red run refuses the skip unless the approved plan accepts it, with its ticket."""
    start(repo)
    repo.write("tests/test_calc.py", SKIPPED_IN_BOTH)
    repo.subagent("test-writer", PASS)
    red, printed = run_verify(repo, "red")
    assert red["status"] == "fail", printed
    assert "test_with_the_tool" in printed
    assert "names its ticket in its reason" in printed


def test_a_skip_the_plan_accepts_passes_both_runs_until_the_plan_drops_it(repo: Repo) -> None:
    repo.prompt("/implement-task P1-01")
    repo.plan(ACCEPTED)
    repo.prompt("approve P1-01")
    repo.write("tests/test_calc.py", SKIPPED_IN_BOTH.replace('reason="needs a tool', 'reason="(P1-01) needs a tool'))
    repo.subagent("test-writer", PASS)
    red, printed = run_verify(repo, "red")
    assert red["status"] == "pass", printed
    repo.write("pkg/calc.py", CODE)
    green, printed = run_verify(repo, "green")
    assert green["status"] == "pass", printed

    task = "docs/progress/tasks/P1-01.md"
    repo.write(task, repo.read(task).replace(ACCEPTED, "Change pkg/calc.py only; tests/test_calc.py proves it."))
    repo.prompt("approve P1-01")
    green, printed = run_verify(repo, "green")
    assert green["status"] == "fail"
    assert "test_with_the_tool was skipped in the red run and is skipped now, so no run saw it fail" in printed


HELPERS = """import pytest

needs_docker = pytest.mark.skipif(True, reason="no docker")


def require(tool):
    return pytest.mark.skipif(True, reason=f"no {tool}")


@pytest.fixture
def browser():
    pytest.skip("no browser here")


def test_plain():
    assert True


@needs_docker
def test_with_the_marker():
    assert True


@require("docker")
def test_with_the_helper():
    assert True


def test_with_the_fixture(browser):
    assert browser


@pytest.mark.usefixtures("browser")
def test_with_the_fixture_by_name():
    assert True
"""
USES = ("test_with_the_marker", "test_with_the_helper", "test_with_the_fixture", "test_with_the_fixture_by_name")


def test_the_count_sees_skips_from_helpers_fixtures_and_marker_variables() -> None:
    found = test_signature(HELPERS)
    assert found["test_plain"]["helper_skips"] == 0
    for name in USES:
        assert found[name]["helper_skips"] == 1, name
    assert found["<helpers>"]["skips"] > 0


def test_using_the_same_fixture_more_isnt_a_new_skip() -> None:
    later = HELPERS.replace("    assert browser\n", "    assert browser\n    assert browser is not None\n")
    red = {"tests/test_x.py": test_signature(HELPERS)}
    assert changed_since_red(red, {"tests/test_x.py": {"functions": test_signature(later)}}) == []


def test_a_test_that_starts_using_a_skipping_fixture_needs_a_red_run() -> None:
    later = HELPERS.replace("def test_plain():", "def test_plain(browser):")
    red = {"tests/test_x.py": test_signature(HELPERS)}
    assert changed_since_red(red, {"tests/test_x.py": {"functions": test_signature(later)}}) == [
        "tests/test_x.py::test_plain gained a skip or xfail after the red run"
    ]
    assert weakened(test_signature(HELPERS), test_signature(later)) == ["test_plain gained a skip or xfail"]


def test_a_skip_added_to_a_helper_needs_a_red_run() -> None:
    later = HELPERS.replace("def require(tool):\n", "def require(tool):\n    pytest.skip('not today')\n")
    red = {"tests/test_x.py": test_signature(HELPERS)}
    assert changed_since_red(red, {"tests/test_x.py": {"functions": test_signature(later)}}) == [
        "tests/test_x.py::<helpers> gained a skip or xfail after the red run"
    ]


def test_a_red_run_from_before_this_count_compares_what_it_has() -> None:
    """Its signatures have no helper_skips and no <helpers>, so only the counts it kept compare."""
    old = {
        name: {key: value for key, value in found.items() if key != "helper_skips"}
        for name, found in test_signature(HELPERS).items()
        if name != "<helpers>"
    }
    assert (
        changed_since_red({"tests/test_x.py": old}, {"tests/test_x.py": {"functions": test_signature(HELPERS)}}) == []
    )


def test_a_nested_class_names_every_class_and_a_class_marker_counts() -> None:
    """pytest names a test in a nested class with every class; a skip on a class skips each test in it."""
    source = (
        "import pytest\n\n\n@pytest.mark.skip(reason='later (BUG-1)')\nclass TestA:\n    class TestB:\n"
        "        def test_c(self):\n            assert True\n"
    )
    found = test_signature(source)
    assert "TestA::TestB::test_c" in found
    assert found["TestA::TestB::test_c"]["skips"] > 0
    assert found["TestA::TestB::test_c"]["tickets"] == ["BUG-1"]


def test_the_tickets_of_a_skip_come_from_its_reason_or_the_helper_it_uses() -> None:
    source = (
        "import pytest\n\nneeds_bash = pytest.mark.skipif(True, reason='no bash (P0-12)')\n\n\n"
        "@needs_bash\ndef test_a():\n    assert True\n\n\n"
        "@pytest.mark.skipif(True, reason='later')\ndef test_b():\n    assert True\n"
    )
    found = test_signature(source)
    assert found["test_a"]["tickets"] == ["P0-12"]
    assert found["test_b"]["tickets"] == []
    assert found["<module>"]["tickets"] == ["P0-12"]


def test_each_skip_keeps_its_own_tickets() -> None:
    source = (
        "import pytest\n\n\n@pytest.mark.skipif(True, reason='later (P1-01)')\n@pytest.mark.skip\n"
        "def test_a():\n    assert True\n"
    )
    found = test_signature(source)["test_a"]
    assert found["tickets"] == ["P1-01"]
    assert found["skip_tickets"] == [[], ["P1-01"]]
