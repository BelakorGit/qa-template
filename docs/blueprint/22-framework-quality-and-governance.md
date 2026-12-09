## 22. Framework quality and governance

The framework is tested and governed like product code: its own unit tests, architecture contracts checked by tools, recorded decisions and a release process that derived projects can follow.

**Tests of the framework (`framework_tests/`)**

- Unit tests for `qakit` and every plugin with fake ports: no browser, no network, under a minute. Core coverage stays at or above 90%.
- Architecture tests: plugins import only `qakit.api` and their own package; `qakit` imports no cloud, AI or load-testing SDK. These are AST checks, so they keep working after a plugin is deleted.
- A lockfile test rejects banned packages such as `pytest-order` and `pytest-dependency`.
- `.env.example` must match the installed plugins' settings, and QA pipeline artifacts must validate against `schemas/`.
- Monthly mutation testing with mutmut on core modules.
- Removal matrix: in a temporary copy, delete each optional folder in turn (every plugin, `apps/qa-console/`, and each set of three CI vendors), re-sync and run `just check`; every combination must pass.
- Pipeline lint on every PR for the vendor you kept: actionlint and zizmor for GitHub Actions (zizmor finds template injection, persisted credentials, broad permissions and unpinned actions), the GitLab CI lint API, an Azure Pipelines preview run, schema validation of `bitbucket-pipelines.yml`. Run profiles, `issue-routing.yaml`, `pentest-scope.yaml` and `config/ai.yaml` validate against their pydantic schemas.
- Tracker and TMS adapters are tested against recorded responses in the PR lane, and once a week against a sandbox project of the real tool.
- The AI pentest scope guard has its own tests: a production host, an expired authorization or a missing scope file must stop the run before any request leaves.
- The budget guard has its own tests: a call whose reservation would cross the monthly limit or a feature's share is refused before any request leaves, and AI work is then skipped with a note, never failed.
- Agent-job verification has its own tests: a diff outside the allowed paths, a changed assertion or a red rerun must stop delivery, and the kill switch must stop every job.
- `qakit mcp` is tested through an in-process MCP client: read tools return redacted evidence, and gated tools refuse without the right autonomy level.
- The builder kit has its own tests, in the template repository only: each hook is unit-tested on recorded event JSON with an allow case and a refuse case, and a config lint checks the Claude Code settings, subagents and skills (section 23, Phase 0.0).

**Static checks**

- ruff for format and lint (E, F, W, I, UP, B, SIM, PT, S, TID, PL, RUF, PERF, ASYNC), with stricter bans for test code in `tests/ruff.toml`.
- pyright in strict mode for `packages/` and `plugins/`, basic mode for `tests/`; ty is opt-in until it leaves beta.
- import-linter for layering inside the monorepo, and deptry for missing or unused dependencies per workspace member.

```toml
# pyproject.toml (excerpt)
[tool.importlinter]
root_packages = ["qakit", "sut"]

[[tool.importlinter.contracts]]
name = "SUT model sits on the kernel, never below it"
type = "layers"
layers = ["sut", "qakit"]

[[tool.importlinter.contracts]]
name = "Pages never call APIs and API clients never touch pages"
type = "independence"
modules = ["sut.shop.pages", "sut.shop.api"]
```

```toml
# tests/ruff.toml
extend = "../pyproject.toml"

[lint]
ignore = ["S101", "PLR2004"]   # asserts and literal status codes are normal in tests

[lint.flake8-tidy-imports.banned-api]
"time.sleep".msg = "Wait on state: expect() or qakit.eventually()."
"httpx2".msg = "Call APIs through sut service objects."
"boto3".msg = "Use qakit ports: message_bus, blob_store, secret_store."
```

**Hooks (prek, pre-commit compatible).** ruff, Gitleaks, `uv lock --check`, a pygrep hook against `wait_for_timeout`, `just ai-sync --check` for drift between .agents/ and each agent's generated files, and schema validation of QA artifacts.

**Releases and updates**

- `qakit` follows semantic versioning with conventional commits and a generated changelog; the template itself is tagged, and derived projects pull changes with `copier update`.
- Renovate groups updates: the Playwright package, Docker image and remote browser server move together; pytest plugins move together; AI SDKs move together. Dev-tool patches auto-merge after a green CI.
- A seven-day cooldown on new releases, set in three places because each covers a different path: `exclude-newer = "7 days"` under `[tool.uv]`, with `required-version = ">=0.9.17"`, for every resolution, transitive dependencies included; `min-release-age=7` in the npm config (npm 11.10+; the value is in days) for playwright-cli and the MCP servers, set by `just setup` and in `docker/Dockerfile`; and Renovate's `minimumReleaseAge: "7 days"` for the updates it proposes. Most malicious releases are found and pulled within days. An urgent security fix gets a one-package exception through `exclude-newer-package`, noted in its pull request.
- CODEOWNERS, or the Git host's path-based required reviewers, covers every top-level folder, including config/run-profiles/; the PR template asks for evidence, markers and "no new sleeps".

**Documentation.** A Zensical site built from `docs/`, organized the Diátaxis way: tutorials (a first UI test in 15 minutes; a first console run for manual testers), how-to guides (a cookbook for iframes, downloads, new tabs, file uploads, user roles and waiting on backends), reference generated from docstrings with mkdocstrings (fixtures, markers, ports, settings and the CLI) and explanation (architecture, conventions and decision records in MADR format). Tutorial code is included from the demo app's tests, so it cannot drift from what CI runs. The first twenty-three records:

| ADR | Decision |
| --- | --- |
| 0001 | uv workspace with delete-to-remove plugins |
| 0002 | Playwright sync API by default |
| 0003 | httpx2 behind an HTTP adapter |
| 0004 | pydantic-settings with layered sources and secret references |
| 0005 | Page objects, components and flows instead of full Screenplay |
| 0006 | Allure Report 3 as the single reporting source |
| 0007 | Locust for load testing |
| 0008 | AI never decides pass or fail |
| 0009 | Test cases as code in Git, with the TMS as a mirror |
| 0010 | Pydantic AI for the QA pipeline runner |
| 0011 | CI vendors as independent plugins; each lane defined once, as a run profile |
| 0012 | IssueTracker and TestManagement ports; bugs filed by a service account that records the reviewer; per-user sign-in optional |
| 0013 | QA Console on FastAPI and PostgreSQL (queue and live events); it runs only reviewed run profiles |
| 0014 | AI pentest only inside an authorized scope file; a finding becomes a bug only after a person confirms it |
| 0015 | Coding agents run headless behind one `CodingAgent` port; a written autonomy policy approves only changes that pass deterministic checks |
| 0016 | One AI budget: a provider workspace limit, a pre-call ledger and per-call caps, with prompt and result caching on by default |
| 0017 | MCP as the agent-facing interface: a pinned, read-only allowlist of outside servers plus the framework's own `qakit mcp` server |
| 0018 | Simpler defaults: a server-rendered QA Console, three small CI ports, one bug-filing module, one tool per job and a lite QA pipeline |
| 0019 | Cheap by default: the default install needs no paid tool, cloud account or AI key, and every heavier module is opt-in with its monthly cost stated |
| 0020 | Hardened supply chain and agent CI: a seven-day release cooldown, zizmor on workflows, MCP tool definitions pinned by hash, and agent jobs that never hold a write token |
| 0021 | Role-first usability: a role map, manual runs and data recipes in the QA Console, a grouped review queue, scaffolding and recorder commands, and a reproduce command on every failure |
| 0022 | One of each: one command line (`qakit`, with `qakit qa`), one failure signature, one definition per AI capability, one home for manual runs and bug drafts; locators healed by ref; generated tests trace to an approved case |
| 0023 | Claude Code builds the template inside a guarded workspace: hooks and permission rules enforce, subagents with a fresh context review, the writer never grades its own work, and the builder kit never ships |

**Health of the test system, with target values.** Flaky rate below 1% of test executions; PR lane median under 15 minutes; a red nightly triaged within one working day; 100% of P1 manual cases either automated or explicitly marked manual-only; escaped defects reviewed every release.

### Young dependencies and their fallbacks

A few tools here are young or change fast. Each sits behind a port, a plugin or a recipe, so replacing one stays inside one folder.

| Dependency | Risk | Fallback |
| --- | --- | --- |
| `pytest-playwright-visual-snapshot` | A small project with few maintainers | A short fixture in the same plugin that compares `page.screenshot()` output with pixelmatch |
| Allure Agent Mode (3.12+) | New; its output may change | The triage skill reads the `allure-results` JSON directly |
| playwright-cli and Playwright MCP | Pre-1.0; commands change between releases | The `just` recipes and `--playwright-debug=cli` |
| Each coding agent's headless flags | Vendors rename flags often | One adapter file per agent, plus the generic `cli` adapter |
| Strix and other AI pentest engines | Young, fast-moving projects | The SARIF importer takes any engine's report, and the ZAP baseline keeps running |
| pytest-impacted | Version 0.x, opt-in | Switch it off and the PR lane runs its usual selection |
| ty | Beta (0.0.x) | pyright stays the gate |
| genai-prices | Its table can lag a provider's price change | Price overrides in `config/ai.yaml` and the monthly comparison with the provider's cost report |
| Playwright's ref APIs (`page.get_by_ref()`, Python code from `normalize()`) | New in 1.64 and 1.65 | The heal call proposes a role or test-id locator instead, checked by the same three green runs |
