# QA template: rules for every coding agent

This repository holds a Python test-automation framework and its tests: pytest, Playwright, Allure 3 and
plugins that delete cleanly.

## Commands
- `just setup`: first run. `just sync`: after adding or deleting a plugin folder.
- `just test ui -m smoke`: the tests of one type, with any pytest arguments. `just test`: all of tests/.
- `just fix`: ruff's fixes and formatting. `just check`: every check.
- `just report`: build and open the Allure report. `just doctor`: check that the settings load.

## Ground rules
- Dependencies point one way: tests -> sut -> qakit. Plugins import only `qakit.api`, and
  qakit never names a plugin or imports a cloud, AI or load-testing SDK.
- Every optional capability is one folder that registers itself through entry points;
  deleting it leaves the build green.
- Settings are typed pydantic models. Secrets are `SecretStr` or `secret://` references and
  never appear in code, logs or Git.
- AI never decides whether a deterministic test passes.

## Conventions
- Page objects and component objects (`sut/<app>/pages`, `components`) hold locators and actions, and wait until they
  are ready. Flows (`sut/<app>/flows`) hold business steps. Service objects (`sut/<app>/api`) hold typed API calls.
- Tests assert; page objects never do.
- Tests own their data: create it through the API, then open the page. They pass in any order and in parallel.
- Locators, in order of preference: role, label or placeholder, `data-testid`, text, scoped CSS.
- URLs, accounts and timeouts come from settings.

## Definition of done
- `just check` passes.
- A new or changed test fails without the change it covers, and passes three times in a row with it.
- The diff holds no secret, and no skipped test without a ticket in its reason.

## Banned patterns
| Never | Do this instead |
| --- | --- |
| `time.sleep`, `wait_for_timeout` | Wait on state: `expect(...)`, `eventually()` |
| XPath, locators by position | Role, label or `data-testid` locators |
| Business assertions in page objects | Assert in the test |
| Tests that need an order or share data, ordering plugins | Arrange through the API, with unique names |
| Hard-coded URLs, credentials or environment checks | Settings and markers |
| Raw HTTP or cloud SDK calls in tests | Service objects and ports |
| Blanket retries | `flaky` with `only_rerun`, or quarantine with a ticket |
| A catch-all `conftest.py` | Small plugin modules with focused fixtures |

<!-- builder-only:start (Copier strips this block from generated projects) -->
## Building the template
- This repository builds the template. The design is docs/blueprint/ (start at README.md). The rules above come from
  its sections 2, 4, 6, 7, 8, 9, 14 and 17, and from ADR 0008.
- The work plan is docs/progress/PLAN.md: one task per session, one commit per task.
- Done is decided by scripts, not by the agent: `just verify` passes for the exact diff, the
  reviews in REVIEW.md find no blocker or major, and the commit gate accepts the commit.
- Only the Claude Code hooks store what the commit gate reads (the approval, the red run, `just verify`'s result and
  the reviews), so for an agent without them the gate by hand, `python3 .claude/hooks/commit_gate.py --check
  "<commit message>"`, passes only a commit that changes nothing outside docs/progress/. For any other change, run
  `just verify` and `just check`, then hand the diff to a person, who reviews and commits it.
- Commit messages: `<type>(<scope>): <summary> [<task id>]`, e.g. `feat(kernel): settings sources [P0-04]`.
- `just check-fast`: format, lint and types on changed files. `just verify`: static checks and the task's tests.
  `just verify red`: new tests fail before the code exists.
- `just check-kit`: the builder kit's checks alone. `just hooks-test`: only its tests.
<!-- builder-only:end -->
