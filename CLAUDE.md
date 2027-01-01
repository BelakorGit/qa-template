# Building the QA template
@AGENTS.md

The spec is docs/blueprint/ (README.md is the index). When the code and the blueprint
disagree, stop and propose an ADR with /new-adr; never deviate silently.

## How work flows
- Work comes from docs/progress/PLAN.md, one task per session: /implement-task <id>.
- Write the plan into the task file first. A person approves it before any code by typing
  `approve <id>`. The hooks refuse code edits until then, and a plan edited after approval
  needs approving again.
- The test-writer subagent writes the tests, and you don't edit them. If one is wrong,
  send it back to the test-writer with the reason.
- Before using a library API, check the installed package or its official docs,
  and name the version in the plan.
- Done means the commit gate accepted the commit. Report commands and results, not a summary.

## Commands
- just check-fast: format, lint and types on changed files, in seconds
- just verify: static checks, then the task's tests three times (in random order and in parallel once
  pytest-randomly and pytest-xdist are installed; it says when they aren't)
- just verify red: proves the test-writer's new tests fail before the code exists
- just check: every check, the product's and the builder kit's. It takes minutes, so run it in the
  background, or in parts: just check-product and just check-kit
- just check-kit: the builder kit's checks alone, which the claude-config workflow runs
- uv add and uv remove need a person, who runs them in a normal terminal: the sandbox keeps the root's
  and each core package's pyproject.toml read-only (ADR 0028); new dependencies follow the cooldown in section 22

## Review findings
Fix blockers and majors, log minors in the task file, and never fix style: ruff owns it.
After two failed attempts at the same fix, stop and mark the task BLOCKED with what you tried.
