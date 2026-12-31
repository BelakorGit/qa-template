"""A skip the person approved in the plan passes the commit gate (P0-12).

P0-12 needed skips that never fire on Linux: three tests that need bash, on Windows, and one for a project without
.github/. The person had approved each in the plan, but the gate couldn't tell, so the person had to commit around
it. Now the gate takes a gained skip when one sentence of the approved plan names the test as `<path>::<test>`, or as
`<path>::<module>` for a skip outside any test, and still refuses one the plan doesn't name. The phase 0 gate found
that any mention passed, also one naming the test as proof, and that no ticket was needed: now that sentence says
skip and gives the ticket that the skip's reason names too.
"""

from __future__ import annotations

import pytest
from conftest import PASS, TEST, Repo, decision, git

COMMIT = "git commit -m 'feat(calc): add [P1-01]'"
PLAN = "Change pkg/calc.py only; tests/test_calc.py proves it."
SKIPPED = 'import sys\n\nimport pytest\n\n\n@pytest.mark.skipif(sys.platform == "win32", reason="needs bash (P1-01)")\n'
# A marker at the top of the file skips each test it marks: `<module>` and the test both gain a skip.
MARKED = (
    'import sys\n\nimport pytest\n\nneeds_bash = pytest.mark.skipif(sys.platform == "win32", reason="bash (P1-01)")\n'
    "\n\n@needs_bash\n"
)


def reason(out: dict) -> str:
    return out.get("hookSpecificOutput", {}).get("permissionDecisionReason", "")


def start(repo: Repo, names: list[str]) -> None:
    named = "".join(f" `tests/test_calc.py::{name}` skips on Windows, which has no bash (P1-01)." for name in names)
    repo.prompt("/implement-task P1-01")
    repo.plan(PLAN + named)
    repo.prompt("approve P1-01")


def finish(repo: Repo) -> dict:
    repo.write("pkg/calc.py", "def add(a, b):\n    return a + b\n")
    repo.verify()
    repo.subagent("code-reviewer", PASS)
    repo.subagent("pattern-reviewer", PASS)
    repo.write("docs/progress/LOG.md", "# Log\n- P1-01 add numbers\n")
    git(repo.root, "add", "-A")
    return repo.gate(COMMIT)


@pytest.mark.parametrize("named", [True, False], ids=["named", "not-named"])
def test_a_skip_added_after_the_red_run(repo: Repo, named: bool) -> None:
    """P0-12's case: the test-writer added the skip in a later round, so the red run never saw it."""
    start(repo, ["test_add"] if named else [])
    repo.write("tests/test_calc.py", TEST)
    repo.subagent("test-writer", PASS)
    repo.verify("red")
    repo.write("tests/test_calc.py", SKIPPED + TEST)
    repo.subagent("test-writer", PASS)

    out = finish(repo)

    if named:
        assert decision(out) is None, reason(out)
    else:
        assert decision(out) == "deny"
        assert "tests/test_calc.py::test_add gained a skip or xfail after the red run" in reason(out)
        assert "one sentence of the task's Plan names it, says skip and gives the same ticket" in reason(out)


@pytest.mark.parametrize(
    ("names", "refused"),
    [
        ([], ["test_add gained", "<module> gained"]),
        (["test_add"], ["<module> gained"]),
        (["test_addition", "<module>"], ["test_add gained"]),  # a longer name doesn't cover a shorter one
        (["test_add", "<module>"], []),
    ],
    ids=["none", "test-only", "longer-name", "both"],
)
def test_an_existing_test_that_gains_a_skip(repo: Repo, names: list[str], refused: list[str]) -> None:
    """Compared with HEAD: each skip the change adds needs its own name in the approved plan."""
    repo.write("tests/test_calc.py", TEST)
    git(repo.root, "add", "-A")
    git(repo.root, "commit", "-qm", "a test")
    start(repo, names)
    repo.write("tests/test_calc.py", MARKED + TEST)
    repo.subagent("test-writer", PASS)
    repo.verify("red")

    out = finish(repo)

    if not refused:
        assert decision(out) is None, reason(out)
        return
    assert decision(out) == "deny"
    for line in refused:
        assert f"tests/test_calc.py: {line} a skip or xfail" in reason(out)
    for name in {"test_add", "<module>"} & set(names):
        assert f"tests/test_calc.py: {name} gained" not in reason(out)


def test_an_unapproved_plan_accepts_no_skip(repo: Repo) -> None:
    """Naming the skip counts only once the person has approved the plan that names it."""
    start(repo, [])
    repo.write("tests/test_calc.py", TEST)
    repo.subagent("test-writer", PASS)
    repo.verify("red")
    repo.write("tests/test_calc.py", SKIPPED + TEST)
    repo.subagent("test-writer", PASS)
    task = "docs/progress/tasks/P1-01.md"  # the plan now names the skip, but nobody approved this version
    repo.write(task, repo.read(task).replace(PLAN, PLAN + " `tests/test_calc.py::test_add` skips on Windows."))

    out = finish(repo)

    assert decision(out) == "deny"
    assert "approve P1-01" in reason(out)
    assert "test_add gained a skip or xfail after the red run" in reason(out)


@pytest.mark.parametrize(
    ("sentence", "skip_reason"),
    [
        (" `tests/test_calc.py::test_add` proves the change on Linux (P1-01).", "needs bash (P1-01)"),
        (" `tests/test_calc.py::test_add` skips on Windows, which has no bash (P1-01).", "needs bash"),
        (" `tests/test_calc.py::test_add` skips on Windows, which has no bash (BUG-9).", "needs bash (P1-01)"),
        (" `tests/test_calc.py::test_add` runs everywhere. Windows skips the shell tests (P1-01).", "bash (P1-01)"),
    ],
    ids=["no-skip-word", "no-ticket-in-the-reason", "another-ticket", "skip-and-ticket-in-another-sentence"],
)
def test_a_skip_needs_one_sentence_that_says_skip_and_a_ticket_in_both(
    repo: Repo, sentence: str, skip_reason: str
) -> None:
    repo.prompt("/implement-task P1-01")
    repo.plan(PLAN + sentence)
    repo.prompt("approve P1-01")
    repo.write("tests/test_calc.py", TEST)
    repo.subagent("test-writer", PASS)
    repo.verify("red")
    repo.write("tests/test_calc.py", SKIPPED.replace("needs bash (P1-01)", skip_reason) + TEST)
    repo.subagent("test-writer", PASS)

    out = finish(repo)

    assert decision(out) == "deny"
    assert "tests/test_calc.py::test_add gained a skip or xfail after the red run" in reason(out)


def test_a_skip_without_a_ticket_next_to_one_the_plan_accepts_is_refused(repo: Repo) -> None:
    """The second round of the phase 0 gate: the tickets of a test's skips were pooled, so a bare skip passed next to
    one whose ticket the plan gives."""
    start(repo, ["test_add"])
    repo.write("tests/test_calc.py", TEST)
    repo.subagent("test-writer", PASS)
    repo.verify("red")
    repo.write("tests/test_calc.py", SKIPPED + "@pytest.mark.skip\n" + TEST)
    repo.subagent("test-writer", PASS)

    out = finish(repo)

    assert decision(out) == "deny"
    assert "tests/test_calc.py::test_add gained a skip or xfail after the red run" in reason(out)
