# QA template: rules for every coding agent

This repository builds a Python test-automation template: pytest, Playwright, Allure 3 and
plugins that delete cleanly. The design is docs/blueprint/ (start at README.md).

## Ground rules
- Dependencies point one way: tests -> sut -> qakit. Plugins import only `qakit.api`, and
  qakit never names a plugin or imports a cloud, AI or load-testing SDK (sections 2 and 4).
- Every optional capability is one folder that registers itself through entry points;
  deleting it leaves the build green (section 6).
- Tests own their data, pass in any order and in parallel, and wait on state, never on time:
  no `time.sleep`, no `wait_for_timeout`, no XPath, no test-ordering plugins (sections 8 and 9).
- Settings are typed pydantic models. Secrets are `SecretStr` or `secret://` references and
  never appear in code, logs or Git (section 7).
- AI never decides whether a deterministic test passes (ADR 0008).

<!-- builder-only:start (Copier strips this block from generated projects) -->
## Building the template
- The work plan is docs/progress/PLAN.md: one task per session, one commit per task.
- Done is decided by scripts, not by the agent: `just verify` passes for the exact diff, the
  reviews in REVIEW.md find no blocker or major, and the commit gate accepts the commit.
- Agents without Claude Code hooks run the same gate by hand before committing:
  `just verify`, then `python3 .claude/hooks/commit_gate.py --check "<commit message>"`.
- Commit messages: `<type>(<scope>): <summary> [<task id>]`, e.g. `feat(kernel): settings sources [P0-04]`.
<!-- builder-only:end -->

## Commands
- `just setup`, `just check-fast`, `just verify`, `just check`
- Phase 0 adds the product recipes from section 14 (sync, test, new, record, debug and the rest).
