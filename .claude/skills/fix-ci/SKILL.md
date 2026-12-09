---
name: fix-ci
description: Fix a red CI run - the verifier reads the failed log, you reproduce it locally, then fix it through the task loop. Use when a pull request's checks fail.
argument-hint: <run id, or nothing for the latest failed run on this branch>
---
1. Spawn the **verifier** to run `gh run view $0 --log-failed` (with no run id, it first runs
   `gh run list --branch <current branch> --limit 5` and picks the latest failure). It returns the
   failing jobs, tests and first error lines.
2. Reproduce locally with the recipe CI ran (`just check`, `just verify` or the lane's
   `just ci-shard ...`). If it passes locally, compare tool versions, environment and the random
   seed the log shows.
3. Fix it inside the task whose pull request failed. If the fix changes that task's plan or files,
   ask the person to approve again. A wrong test goes back to the test-writer.
4. Run `just verify` and /review, commit through the gate, and tell the person to push.
