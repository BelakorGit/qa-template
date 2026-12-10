---
name: review
description: Run the reviewers the current diff needs (code-reviewer and pattern-reviewer always, security-reviewer for sensitive paths) in parallel and collect their records. Use after `just verify` passes and before committing.
allowed-tools: Bash(python3 .claude/hooks/checks.py *) Bash(git status *)
---
Reviewers this diff needs (from .claude/hooks/policy.toml):
!`python3 .claude/hooks/checks.py reviewers`

Changed files:
!`git status --short`

1. Spawn every reviewer listed above at once, in parallel. Give each the task id and one line on
   what changed; don't pass your own opinion of the code, since they read the diff themselves.
2. Each returns one JSON record (as text, or through SubagentHandback when it runs in the
   background), and record.py stores it with the diff's hash. A record the hook sends back is the
   reviewer's to fix, not yours.
3. Report each reviewer's verdict, then every blocker and major with its file and line. Fix those,
   log minors in the task file, and after any change run `just verify` and this review again.
