---
name: implement-task
description: Run one task from docs/progress/tasks end to end - plan, a person's approval, failing tests first, code, verify, review, commit gate. Use when the person types /implement-task <id>.
argument-hint: <task id, e.g. P1-03>
disable-model-invocation: true
allowed-tools: Bash(cat *) Bash(echo *) Bash(git status *) Bash(python3 .claude/hooks/checks.py *)
---
# Implement $0

Where the work starts (this fetches origin, so a task file merged on GitHub isn't read from an old main):
!`python3 .claude/hooks/checks.py base || echo "STOP: give the person the command above and wait. Don't update main yourself."`

The task file:
!`cat docs/progress/tasks/$0.md || echo "There is no task $0: stop and tell the person."`

Repository state:
!`git status --short --branch`

Work through these steps in order. Don't skip one, and change only the task's `files`.

1. **Load.** If the check at the top printed STOP, give the person its command and stop there.
   Otherwise read the task file above, then only the blueprint sections in its `sections`
   (docs/blueprint/NN-*.md; for a long section, Grep for the subsection it names). If a task in
   `depends` isn't `done`, stop and tell the person. Work on the branch `task/$0`
   (`git switch -c task/$0`, or `git switch task/$0` if it exists).
2. **Plan.** Replace the placeholder under `## Plan` with: the files you'll create or change, the
   approach in a few lines, each library API you'll rely on with its installed version (check the
   installed package or its official docs, never memory), and how each acceptance check will be
   proven. A test that is to gain a skip or xfail needs the person: give its reason a ticket, such
   as the task id, and name it in one sentence of the plan that says skip and gives the same ticket:
   `<path>::<test>`, or `<path>::<module>` for one outside any test. A new test that skips in the red
   run needs that too.
   Set `status: planned`. Spawn the **pattern-reviewer** on the plan and fix its blockers
   and majors. Then stop and ask the person to read the plan and type `approve $0`.
3. **Approval.** The prompt hook records it. Set `status: approved`. Changing the plan or `files`
   afterwards voids the approval, so ask again if you must.
4. **Tests first.** Spawn the **test-writer** with the task id. Then spawn the **verifier** to run
   `just verify red`: every new or changed test must fail before the code exists, and none may skip
   unless the plan accepts the skip. Before any code, `python3 .claude/hooks/checks.py records`
   must show the red run as filed for the test-writer's current tests. Of a file that
   already existed, the red run takes only those, unless its helpers or fixtures changed too: then
   it takes the whole file. A test that already passes, or is broken rather than red, goes back to
   the test-writer with the verifier's output.
5. **Code.** Write the code and the docs the task names until its tests pass. Never edit the
   test-writer's tests; if one is wrong, send it back to the test-writer with the reason. A change
   your plan allows in an existing test file, made with Edit or Write, stays yours: the
   test-writer's snapshot leaves that file out, and the commit gate still compares it with HEAD.
6. **Verify.** Spawn the **verifier** to run `just verify`: static checks, then the task's tests
   three times. Fix what fails.
7. **Review.** Run /review. Fix every blocker and major, log minors under `## Log`, then run
   `just verify` and /review again, because records belong to the exact diff. Change nothing while
   a reviewer or the verifier runs: its record is filed only for the diff it started on. If two review rounds
   still leave a blocker or major, set `status: blocked`, write what you tried under `## Log`, stop.
   A test a reviewer sends back goes to the test-writer. Extra assertions in a test the red run saw
   still count; a new or rewritten test needs a red run of its own, so ask the person how first.
8. **Commit.** Set `status: done` in the task file and in its row in docs/progress/PLAN.md, and add
   one line to docs/progress/LOG.md (`- <date> $0 <title>: <summary>`). Stage the changed
   files by name with `git add <file> ...` (`git add -A` trips over the sandbox's empty placeholders).
   Then run `git commit -m "<type>(<scope>): <summary> [$0]"` as a Bash command of its own, with
   nothing before or after it; a second `-m` adds a body or trailer. The commit gate decides; if it
   refuses, fix what it names and return to the step it points to.
9. **Report.** List the commands you ran and their results, each reviewer's verdict and the minors
   you logged. The person pushes `task/$0`, opens the pull request and merges it.
