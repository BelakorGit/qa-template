---
name: phase-gate
description: Close a phase - run its exit gate, review the whole phase for drift, re-check the next phase's task files, and write docs/progress/gates/phase-<n>.md. Use when the person types /phase-gate <n>.
argument-hint: <phase, e.g. 1>
disable-model-invocation: true
allowed-tools: Bash(python3 .claude/hooks/checks.py *)
---
# Phase $0 gate

Tasks in this phase:
!`python3 .claude/hooks/checks.py phase $0`

The phase's last task is its gate task: start it with /implement-task like any other, then run
these checks in order and record each command and result.

1. Every other task in the phase is `done`; if not, stop and list what's left.
2. Spawn the **verifier** to run `just check` three times in a row, each as a command of its own, and
   to report each exit code. All three must be green.
3. From phase 1: kernel coverage stays at or above 90%
   (`uv run pytest framework_tests --cov=qakit --cov-fail-under=90`), and mutmut runs on the core
   modules this phase changed; list every surviving mutant as killed or justified.
4. From phase 3: the removal matrix passes (`just removal-matrix`).
5. The phase's own exit gate from PLAN.md: run each of its checks.
6. Whole-phase review: spawn the **code-reviewer** and **pattern-reviewer** on everything since the
   phase began (`git diff <commit before the phase's first task>..HEAD`), to catch drift that no
   single task showed, and the **security-reviewer** on the parts that touch a path in policy.toml
   `[reviewers] security_paths`. record.py keeps one record per reviewer and diff, so the gate
   report holds every verdict.
7. Re-check the next phase's task files against the code that now exists: sections, files and
   acceptance checks. Put the changes you propose in the gate report for the person.
8. Write docs/progress/gates/phase-$0.md with every check, its command, its result, the reviewers'
   verdicts and any open items, then finish the gate task through the commit gate. The person
   tags the merge `phase-$0-done`.
