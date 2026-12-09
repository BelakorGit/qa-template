## 2. Design principles

Fourteen rules decide every trade-off; when two rules conflict, the one higher in the table wins. Each rule names the tool that enforces it, so the architecture cannot erode quietly.

| # | Principle | The rule | Enforced by |
| --- | --- | --- | --- |
| 1 | Delete-to-remove | Every optional capability is one folder that registers itself; nothing references it by name | Plugin-removal CI matrix |
| 2 | Ports before vendors | Tests depend on capabilities (`message_bus`, `secret_store`), never on Azure, AWS or GCP SDKs | AST architecture test, ruff banned imports in `tests/` |
| 3 | One-way dependencies | `tests → sut → qakit`; plugins depend on `qakit` only; core knows no plugin | import-linter layer contracts, plugin import test |
| 4 | Hermetic, isolated tests | Each test owns its browser context and data and passes in any order, in parallel | pytest-xdist and pytest-randomly in every lane, cleanup tracker |
| 5 | Arrange by API, act by UI | Set state through APIs or factories; drive the UI only for the behaviour under test | `AGENTS.md` rule, review skill |
| 6 | Wait on state, never on time | Auto-waiting locators, web-first `expect`, `eventually()` polling for backends | ruff banned-api on `time.sleep`, hook blocking `wait_for_timeout` |
| 7 | Typed at every edge | Config, payloads and QA artifacts are pydantic models; bad config fails the session before test one | pyright strict on `qakit` and plugins, settings validation |
| 8 | Evidence by default | Every failure carries trace, video, screenshot, logs, HTTP exchanges and a correlation ID; no rerun needed to debug | Core evidence hook, verified by a framework test that fails a sample test and checks every attachment |
| 9 | Environment is configuration | The same code runs local, Docker, CI and prod-safe synthetic modes, selected by settings and markers | Settings model, marker policy hook |
| 10 | Secure by default | No secrets in code or logs, OIDC in CI, destructive tests blocked where not allowed | `SecretStr` redaction, Gitleaks, environment capability flags, a seven-day release cooldown |
| 11 | AI proposes, a person or a written policy approves, assertions decide | Agents generate, heal and triage on branches; a person approves, or the autonomy policy merges changes that pass every deterministic check; assertions decide pass or fail | Branch protection, required checks, the autonomy policy, evals |
| 12 | Boring core, swappable edges | Core uses only mature libraries; fast-moving tools (AI, emulators, visual SaaS) live in plugins | AST architecture test: core imports no cloud, AI or load-testing SDK |
| 13 | Pay only for what you use | The default install needs no paid service and no AI; each paid or heavy module is opt-in, and its monthly cost is stated before it is switched on | Copier defaults, the AI budget limit, the removal matrix |
| 14 | Easy for every role | Each role has one place to start: manual testers the QA Console, automation QAs their IDE and `just`; common tasks take one command or one button | Scaffolding and recorder commands, accessibility and keyboard tests for the console, tutorials built from tested code |
