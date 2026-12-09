## 1. Goal and scope

One clone-and-trim Python template that gives any team a complete, tool-enforced test architecture on day one: delete what you don't use, add keys for what you keep, run. Every capability is either core (always present) or a self-contained folder whose deletion leaves a green build.

| Goal | How we know it is met |
| --- | --- |
| Universal coverage | Folders and standards exist for UI, API, contract, integration, performance, security, accessibility, visual, resilience, mobile, data and AI-feature testing, plus an agentic manual QA pipeline |
| Delete-to-remove modularity | A CI job deletes each optional plugin in turn, re-syncs and runs the framework self-tests; every run must pass |
| Cloud by configuration | Keeping `plugins/cloud-azure` and filling its keys (or OIDC in CI) is the whole setup; tests talk to ports, never to a vendor SDK |
| Enforced clean architecture | Layer and independence rules are checked by import-linter and ruff in CI, not by reviewer memory |
| Reliable results | Tests are isolated, parallel-safe and seed-reproducible; flaky tests are detected and quarantined automatically |
| Self-explaining failures | Each failure in Allure carries steps, Playwright trace, video, network log, request/response, a backend trace link and an optional AI triage note |
| AI-native | Coding agents read one rule set (`AGENTS.md`), generate and heal tests through skills, and drive a human-gated manual QA pipeline |
| Any CI, one at a time | Each CI vendor is one plugin plus the file its vendor requires; deleting the other three leaves every lane working, and the removal matrix proves it in CI |
| Manual QA in the loop | Manual testers start premade run profiles in the QA Console, watch each step live, review failures and file a valid bug in the right project with one confirmed click |
| Linked to test management | Results reach the team's test management tool after every run, and every bug links back to its run, Allure report and trace |
| AI-assisted security | AI pentest agents probe authorized test environments on a schedule; each finding carries a reproducible proof and becomes a bug only after a person confirms it |
| Predictable AI spend | One monthly limit in `config/ai.yaml`, held by a provider workspace limit and a pre-call ledger; when the money runs out, AI features stop and every test still runs |
| Works with any coding agent | Claude Code, Codex, Copilot, Cursor, Gemini CLI and OpenCode read the same rules, skills and MCP servers, rendered from one source by `just ai-sync` |
| Autonomous where verifiable | Coding agents run headless without a person when deterministic checks prove the result; everything else waits for review |
| Cheap and quick to start | The default install needs no paid tool, cloud account or AI key and reaches a green smoke run within 30 minutes of `copier copy`; every heavier module is opt-in, with its monthly cost stated first (section 0) |
| Friendly for every role | A manual tester runs suites, manual cases and test data recipes from the QA Console alone; an automation QA scaffolds, records, debugs and reproduces a failure with one command each; setup works on Windows and behind company proxies (sections 0, 14 and 20) |

**Fixed choices.** Python with pytest as the only runner, Allure as the single reporting source, Playwright for 100% of UI automation.

**Non-goals.** No Selenium, Robot Framework or JavaScript test code in the core path, and no low-code layer. AI never decides pass/fail of a deterministic regression test; AI-feature evals are the deliberate exception.

**Assumptions to confirm.** Systems under test are web apps plus HTTP and event-driven backends on Azure, AWS or GCP. CI can be GitHub Actions, Azure DevOps, GitLab or Bitbucket: each is an independent plugin, none is primary, and a repository keeps only the one it uses. Bugs and test cases go to the tools the team already has (Jira, Azure Boards, Xray, Zephyr, TestRail, Azure Test Plans or Qase), each behind its own deletable plugin. Names are placeholders: core package and CLI `qakit`, QA pipeline commands `qakit qa`, web app QA Console.

### One pipeline from story to release

Automation and manual QA share one path. Each step writes files or results that the next step reads, and a few IDs join them, so a bug found by a manual tester and one found in CI land in the same report, the same tracker and the same traceability file.

| Step | Who | Where | What comes out | Joined by |
| --- | --- | --- | --- | --- |
| 1. Design | QA pipeline agents, then a reviewer | `qakit qa run <story>` in `qa_pipeline/` | Reviewed test cases in Git, with risks and a coverage map | Story key and case ID (`TC-SHOP-142-03`) |
| 2. Prepare | The pipeline's `preparer`, reviewed by automation QA | A pull request | A manual run profile, the data recipes the cases need, cases marked `automation: candidate` | Case ID |
| 3. Automate | Automation QA, or a `generate_test` agent job | `packages/sut` and `tests/` | pytest tests | The `tms` marker holds the case ID |
| 4. Run | CI lanes and the QA Console | Run profiles | Allure results, automated and manual in one report | Run ID |
| 5. Review | Manual tester or reviewer | The console's review queue | One decision per group of failures with one cause | Failure signature |
| 6. File | The reviewer confirms | `qakit.defects`, then the tracker | A bug with evidence, linked to its run, report and trace | Bug key and signature |
| 7. Learn | The framework | Allure known issues, quarantine, healed locators | The next run sorts known failures, flaky tests leave the gating lanes, fixes arrive as pull requests | Signature and bug key |
| 8. Report | QA lead | Allure, the TMS if installed, `traceability.csv` | The quality-gate verdict and the release summary | All of the above |

Each step also works alone: a team without the QA pipeline writes cases by hand, a team without the console reviews failures in Allure, and a team without AI does every step by hand with the same files.
