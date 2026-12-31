# Work plan

Every phase of blueprint §23, split into tasks that each fit one session and end in one commit.
Each task file in tasks/ names the blueprint sections to read, the paths it may change and its
acceptance checks. Later phases are drafts: the gate task that closes each phase re-checks the
next phase's task files against the code that exists by then.

## How to run it
- In Claude Code: `/implement-task <id>`; read the plan Claude writes, then type `approve <id>`.
  Each phase ends with its gate task and `/phase-gate <n>`.
- To approve every written plan in a phase at once: `approve phase <n>`.
- `python3 .claude/hooks/checks.py next` lists the tasks that are ready to start.
- Statuses: todo, planned, approved, done, or blocked. Phases 4, 5 and 6 can run in parallel
  after phase 3; phase 7 needs 5 and 6; phase 8 needs 7.

## Phase 0.0 · Claude workspace

Scope: CLAUDE.md, REVIEW.md, path rules, five subagents, six skills; tested hooks, permissions, sandbox, task plan and log.

Exit gate: hook tests green and bad edits refused; a dry-run task passes every gate.

| Task | Title | Depends on | Owner | Status |
| --- | --- | --- | --- | --- |
| [P0.0-01](tasks/P0.0-01.md) | Review and commit the builder kit by hand | – | person | done |
| [P0.0-02](tasks/P0.0-02.md) | Protect main on GitHub | P0.0-01 | person | done |
| [P0.0-03](tasks/P0.0-03.md) | Dry run of the task loop on a scratch branch | P0.0-02 | claude | done |

## Phase 0 · Foundation

Scope: uv workspace, qakit skeleton, settings, logging, Allure baseline; ruff, pyright, import-linter, prek, Docker image, AGENTS.md.

Exit gate: `just check` green in CI; `qakit doctor` passes.

| Task | Title | Depends on | Owner | Status |
| --- | --- | --- | --- | --- |
| [P0-01](tasks/P0-01.md) | uv workspace root and package skeletons | P0.0-03 | claude | done |
| [P0-02](tasks/P0-02.md) | ruff and pyright with the section 22 rule sets | P0-01 | claude | done |
| [P0-03](tasks/P0-03.md) | Architecture contracts: import-linter, deptry and the AST test | P0-02 | claude | done |
| [P0-04](tasks/P0-04.md) | Typed settings with layered sources and secret references | P0-03 | claude | done |
| [P0-05](tasks/P0-05.md) | Logging with redaction and run context | P0-04 | claude | done |
| [P0-06](tasks/P0-06.md) | pytest plugin skeleton, markers and strict config | P0-05 | claude | done |
| [P0-07](tasks/P0-07.md) | Allure 3 baseline and the @step decorator | P0-06 | claude | done |
| [P0-08](tasks/P0-08.md) | prek git hooks | P0-07 | claude | done |
| [P0-09](tasks/P0-09.md) | Runner image and devcontainer | P0-08 | claude | done |
| [P0-10](tasks/P0-10.md) | qakit command line, doctor and config show | P0-09 | claude | done |
| [P0-11](tasks/P0-11.md) | AGENTS.md and the product recipes | P0-10 | claude | done |
| [P0-12](tasks/P0-12.md) | CI for the template repository | P0-11 | claude | done |
| [P0-14](tasks/P0-14.md) | Fix the product findings of the phase 0 gate | P0-12 | claude | done |
| [P0-13](tasks/P0-13.md) | Phase 0 exit gate | all of phase 0 | claude | todo |

## Phase 1 · UI and API core

Scope: demo_app, sut layer: pages, components, flows, services, models; factories, cleanup tracker, auth states, markers, xdist, evidence.

Exit gate: suite green 3 runs in a row; every failure has full evidence.

| Task | Title | Depends on | Owner | Status |
| --- | --- | --- | --- | --- |
| [P1-01](tasks/P1-01.md) | Demo shop app to test against | P0-13 | claude | todo |
| [P1-02](tasks/P1-02.md) | HTTP adapter with traced, masked exchanges | P1-01 | claude | todo |
| [P1-03](tasks/P1-03.md) | Auth strategies and token caching | P1-02 | claude | todo |
| [P1-04](tasks/P1-04.md) | ApiService base, generated models and the shop services | P1-03 | claude | todo |
| [P1-05](tasks/P1-05.md) | Factories, unique names and the cleanup tracker | P1-04 | claude | todo |
| [P1-06](tasks/P1-06.md) | eventually() and assertion helpers | P1-05 | claude | todo |
| [P1-07](tasks/P1-07.md) | BasePage, BaseComponent and browser defaults | P1-06 | claude | todo |
| [P1-08](tasks/P1-08.md) | Auth states per role and worker | P1-07 | claude | todo |
| [P1-09](tasks/P1-09.md) | The shop's SUT model: facade, pages, components, flows, services | P1-08 | claude | todo |
| [P1-10](tasks/P1-10.md) | First UI and API tests against the demo shop | P1-09 | claude | todo |
| [P1-11](tasks/P1-11.md) | Failure evidence pack | P1-10 | claude | todo |
| [P1-12](tasks/P1-12.md) | Parallel runs, timeouts, reruns and quarantine | P1-11 | claude | todo |
| [P1-13](tasks/P1-13.md) | Scaffolding, recorder, debug and editor files | P1-12 | claude | todo |
| [P1-14](tasks/P1-14.md) | Phase 1 exit gate | all of phase 1 | claude | todo |

## Phase 2 · Reporting and CI

Scope: lanes as run profiles, sharding, Allure 3 history and gates; the ci-* plugin for your vendor, report publishing, Renovate.

Exit gate: PR lane within its 15-minute budget; a report link on every run.

| Task | Title | Depends on | Owner | Status |
| --- | --- | --- | --- | --- |
| [P2-01](tasks/P2-01.md) | Run profiles and qakit run | P1-14 | claude | todo |
| [P2-02](tasks/P2-02.md) | Sharding by duration with a shared seed | P2-01 | claude | todo |
| [P2-03](tasks/P2-03.md) | Failure signature, fingerprint and categories | P2-02 | claude | todo |
| [P2-04](tasks/P2-04.md) | Report merge, history and the quality-gate exit code | P2-03 | claude | todo |
| [P2-05](tasks/P2-05.md) | CI ports and entry-point lookup | P2-04 | claude | todo |
| [P2-06](tasks/P2-06.md) | ci-github plugin and the four lanes | P2-05 | claude | todo |
| [P2-07](tasks/P2-07.md) | ci-azure-devops plugin | P2-06 | claude | todo |
| [P2-08](tasks/P2-08.md) | ci-gitlab plugin | P2-07 | claude | todo |
| [P2-09](tasks/P2-09.md) | ci-bitbucket plugin | P2-08 | claude | todo |
| [P2-10](tasks/P2-10.md) | Report publishing and the link on every run | P2-09 | claude | todo |
| [P2-11](tasks/P2-11.md) | Renovate with grouped updates and a release cooldown | P2-10 | claude | todo |
| [P2-12](tasks/P2-12.md) | Impact selection for the PR lane (opt-in) | P2-11 | claude | todo |
| [P2-13](tasks/P2-13.md) | Phase 2 exit gate | all of phase 2 | claude | todo |

## Phase 3 · Plugin kernel and clouds

Scope: registry, ports, hooks, cloud-azure, cloud-aws, cloud-gcp; emulators, OIDC in CI, qakit config and doctor commands.

Exit gate: each plugin deletable with the build still green.

| Task | Title | Depends on | Owner | Status |
| --- | --- | --- | --- | --- |
| [P3-01](tasks/P3-01.md) | Plugin registry with graceful absence | P2-13 | claude | todo |
| [P3-02](tasks/P3-02.md) | Kernel hookspecs and the requires marker | P3-01 | claude | todo |
| [P3-03](tasks/P3-03.md) | The kernel ports and their local stand-ins | P3-02 | claude | todo |
| [P3-04](tasks/P3-04.md) | Plugin import rules as architecture tests | P3-03 | claude | todo |
| [P3-05](tasks/P3-05.md) | cloud-azure plugin | P3-04 | claude | todo |
| [P3-06](tasks/P3-06.md) | cloud-aws plugin | P3-05 | claude | todo |
| [P3-07](tasks/P3-07.md) | cloud-gcp plugin | P3-06 | claude | todo |
| [P3-08](tasks/P3-08.md) | qakit config example, plugins and doctor across plugins | P3-07 | claude | todo |
| [P3-09](tasks/P3-09.md) | OIDC federation in CI for each cloud | P3-08 | claude | todo |
| [P3-10](tasks/P3-10.md) | Slack and Teams notifier plugins | P3-09 | claude | todo |
| [P3-11](tasks/P3-11.md) | browsers-grid plugin | P3-10 | claude | todo |
| [P3-12](tasks/P3-12.md) | The removal matrix | P3-11 | claude | todo |
| [P3-13](tasks/P3-13.md) | Phase 3 exit gate | all of phase 3 | claude | todo |

## Phase 4 · Non-functional suite

Scope: contract, performance, security, accessibility, visual, resilience; each as a plugin plus its tests folder and a nightly gate.

Exit gate: every test type has a numeric gate running in the nightly lane.

| Task | Title | Depends on | Owner | Status |
| --- | --- | --- | --- | --- |
| [P4-01](tasks/P4-01.md) | contract-pact plugin and schema contracts | P3-13 | claude | todo |
| [P4-02](tasks/P4-02.md) | Schemathesis fuzzing and stateful API tests | P4-01 | claude | todo |
| [P4-03](tasks/P4-03.md) | perf-locust plugin with gated load shapes | P4-02 | claude | todo |
| [P4-04](tasks/P4-04.md) | Front-end performance budgets | P4-03 | claude | todo |
| [P4-05](tasks/P4-05.md) | security-zap plugin | P4-04 | claude | todo |
| [P4-06](tasks/P4-06.md) | Authorization matrix, headers and privacy checks | P4-05 | claude | todo |
| [P4-07](tasks/P4-07.md) | a11y-axe plugin and keyboard journeys | P4-06 | claude | todo |
| [P4-08](tasks/P4-08.md) | visual-snapshots plugin | P4-07 | claude | todo |
| [P4-09](tasks/P4-09.md) | Resilience tests with Toxiproxy | P4-08 | claude | todo |
| [P4-10](tasks/P4-10.md) | Integration plugins: db-sql, messaging-kafka, email-mailpit | P4-09 | claude | todo |
| [P4-11](tasks/P4-11.md) | mobile-appium plugin (optional) | P4-10 | claude | todo |
| [P4-12](tasks/P4-12.md) | Nightly lane: a numeric gate per test type | P4-11 | claude | todo |
| [P4-13](tasks/P4-13.md) | Phase 4 exit gate | all of phase 4 | claude | todo |

## Phase 5 · AI layer

Scope: AGENTS.md, skills, ai-sync for any agent, ai-core triage, qakit mcp; budget ledger and caching, locator healing, agent jobs, AI pentest.

Exit gate: a replayed month stays under the cap; seeded breaks and flaws are caught.

| Task | Title | Depends on | Owner | Status |
| --- | --- | --- | --- | --- |
| [P5-01](tasks/P5-01.md) | Product AGENTS.md files and the core skills | P3-13 | claude | todo |
| [P5-02](tasks/P5-02.md) | Remaining skills and neutral subagent definitions | P5-01 | claude | todo |
| [P5-03](tasks/P5-03.md) | just ai-sync renderers for every agent | P5-02 | claude | todo |
| [P5-04](tasks/P5-04.md) | ai-core gateway and the budget ledger | P5-03 | claude | todo |
| [P5-05](tasks/P5-05.md) | Caching, routing and effort on every call | P5-04 | claude | todo |
| [P5-06](tasks/P5-06.md) | Failure triage notes | P5-05 | claude | todo |
| [P5-07](tasks/P5-07.md) | Ref-based locator healing | P5-06 | claude | todo |
| [P5-08](tasks/P5-08.md) | Bug drafts | P5-07 | claude | todo |
| [P5-09](tasks/P5-09.md) | CodingAgent port, Claude adapter and verified delivery | P5-08 | claude | todo |
| [P5-10](tasks/P5-10.md) | Other coding-agent adapters | P5-09 | claude | todo |
| [P5-11](tasks/P5-11.md) | qakit mcp server | P5-10 | claude | todo |
| [P5-12](tasks/P5-12.md) | AI pentest plugin with the scope guard | P5-11 | claude | todo |
| [P5-13](tasks/P5-13.md) | Budget replay and seeded-flaw harness | P5-12 | claude | todo |
| [P5-14](tasks/P5-14.md) | Phase 5 exit gate | all of phase 5 | claude | todo |

## Phase 6 · Test management and QA Console

Scope: IssueTracker and TestManagement ports, tracker and TMS adapters; QA Console: run profiles, live view, review, Create bug.

Exit gate: a manual tester files a valid bug from a profile run, unaided.

| Task | Title | Depends on | Owner | Status |
| --- | --- | --- | --- | --- |
| [P6-01](tasks/P6-01.md) | Tracker ports and the qakit.defects module | P3-13 | claude | todo |
| [P6-02](tasks/P6-02.md) | tracker-jira adapter | P6-01 | claude | todo |
| [P6-03](tasks/P6-03.md) | tracker-azure-boards adapter | P6-02 | claude | todo |
| [P6-04](tasks/P6-04.md) | tms-xray adapter | P6-03 | claude | todo |
| [P6-05](tasks/P6-05.md) | tms-testrail adapter | P6-04 | claude | todo |
| [P6-06](tasks/P6-06.md) | tms-azure-test-plans adapter | P6-05 | claude | todo |
| [P6-07](tasks/P6-07.md) | QA Console skeleton: app, database, sign-in, audit log | P6-01 | claude | todo |
| [P6-08](tasks/P6-08.md) | Profiles screen and queued runs | P6-07 | claude | todo |
| [P6-09](tasks/P6-09.md) | Live view through console-reporter and server-sent events | P6-08 | claude | todo |
| [P6-10](tasks/P6-10.md) | Review queue grouped by failure signature | P6-09 | claude | todo |
| [P6-11](tasks/P6-11.md) | Create bug flow | P6-10, P5-08 | claude | todo |
| [P6-12](tasks/P6-12.md) | Manual runs | P6-11 | claude | todo |
| [P6-13](tasks/P6-13.md) | Data recipes | P6-12 | claude | todo |
| [P6-14](tasks/P6-14.md) | Console accessibility and its own test suite | P6-13 | claude | todo |
| [P6-15](tasks/P6-15.md) | Phase 6 exit gate | all of phase 6 | claude | todo |

## Phase 7 · Agentic QA pipeline

Scope: schemas, runner, lite and full profiles, gates, MCP tools, TMS sync; knowledge base, deterministic design helpers, golden evals.

Exit gate: one real story end to end, with every gate signed.

| Task | Title | Depends on | Owner | Status |
| --- | --- | --- | --- | --- |
| [P7-01](tasks/P7-01.md) | qa_pipeline member and its schemas | P5-14, P6-15 | claude | todo |
| [P7-02](tasks/P7-02.md) | Deterministic test-design helpers | P7-01 | claude | todo |
| [P7-03](tasks/P7-03.md) | The runner: qakit qa commands, state and gates | P7-02 | claude | todo |
| [P7-04](tasks/P7-04.md) | Lite profile stages | P7-03 | claude | todo |
| [P7-05](tasks/P7-05.md) | Full profile stages | P7-04 | claude | todo |
| [P7-06](tasks/P7-06.md) | Exploratory sessions inside a fence | P7-05 | claude | todo |
| [P7-07](tasks/P7-07.md) | Knowledge base | P7-06 | claude | todo |
| [P7-08](tasks/P7-08.md) | Golden evals for the pipeline | P7-07 | claude | todo |
| [P7-09](tasks/P7-09.md) | Pipeline MCP tools, TMS sync and qa-* skills | P7-08 | claude | todo |
| [P7-10](tasks/P7-10.md) | Phase 7 exit gate | all of phase 7 | claude | todo |

## Phase 8 · Template release

Scope: Copier questions (cloud, CI vendor, trackers), docs site, v1.0; copier update path tested on a derived project.

Exit gate: a generated Azure + web + API project passes CI on its first run.

| Task | Title | Depends on | Owner | Status |
| --- | --- | --- | --- | --- |
| [P8-01](tasks/P8-01.md) | Copier template and questions | P7-10 | claude | todo |
| [P8-02](tasks/P8-02.md) | Generation matrix in CI | P8-01 | claude | todo |
| [P8-03](tasks/P8-03.md) | copier update path | P8-02 | claude | todo |
| [P8-04](tasks/P8-04.md) | Documentation site | P8-03 | claude | todo |
| [P8-05](tasks/P8-05.md) | Setup checks and the first-run promise | P8-04 | claude | todo |
| [P8-06](tasks/P8-06.md) | Release v1.0 | P8-05 | claude | todo |
| [P8-07](tasks/P8-07.md) | Phase 8 exit gate | all of phase 8 | claude | todo |
