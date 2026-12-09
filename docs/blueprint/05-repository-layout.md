## 5. Repository layout

One monorepo with four zones: the framework kernel (`packages/qakit`), the model of your systems under test (`packages/sut`), deletable capability plugins (`plugins/`), and tests grouped by test type. Tags mark tiers: **\[core\]** always stays, **\[std\]** recommended, **\[opt\]** keep only what you use, and **\[repo\]** stays in the template repository, where Claude Code builds it, and Copier leaves it out.

```text
qa-platform/
├── AGENTS.md                     # [core] the one rule set every coding agent reads
├── CLAUDE.md  REVIEW.md          # [repo] builder notes and review rules for Claude Code (section 23, Phase 0.0)
├── pyproject.toml                # [core] uv workspace root + pytest, ruff, pyright, import-linter config
├── uv.lock  .python-version
├── justfile                      # [core] setup · sync · check · test · new · record · debug · watch · run · data · qa · report · ci-* · pentest · doctor · ai-sync · agent · budget
├── allurerc.yaml                 # [core] Allure 3: history, categories, environments, quality gates
├── .env.example                  # [core] generated from installed plugins: `qakit config example`
├── config/                       # [core] non-secret settings: base.toml + envs/{local,dev,staging,prod}.toml
│   ├── run-profiles/             # [std] reviewed runs: CI lanes and manual QA profiles (sections 16, 20)
│   ├── data-recipes/             # [std] reviewed one-button test data for manual testers (section 20)
│   ├── ai.yaml                   # [std] AI budget, models, caching, agents, autonomy (section 17)
│   ├── issue-routing.yaml        # [std] test labels → tracker project, issue type, fields (section 19)
│   └── pentest-scope.yaml        # [opt] authorized targets, limits and time window (section 12)
├── packages/
│   ├── qakit/src/qakit/          # [core] framework kernel
│   │   ├── api.py                # public facade: the only import surface for plugins
│   │   ├── config/               # settings model, sources, doctor checks
│   │   ├── plugins/              # registry, hookspecs, requires-marker
│   │   ├── ports/                # Protocols: SecretStore, BlobStore, MessageBus, IdentityProvider,
│   │   │                         #   TelemetryQuery, Notifier, CiContext, CiReporter, CiTrigger,
│   │   │                         #   IssueTracker, TestManagement, LlmClient
│   │   ├── http/                 # HttpClient adapter (httpx2), auth strategies, ApiService base
│   │   ├── ui/                   # BasePage, BaseComponent, browser providers, auth state, network helpers
│   │   ├── data/                 # factory base, unique names, ResourceTracker
│   │   ├── assertions/           # eventually(), soft checks, matcher re-exports
│   │   ├── reporting/            # Allure labels, @step, attachments, categories, failure signatures and fingerprints
│   │   ├── defects/              # the one bug-filing path: duplicate check, templates, routing, outbox
│   │   ├── observability/        # structlog, secret redaction, trace context
│   │   ├── pytest_plugin/        # core fixtures, CLI options, marker policy, evidence hooks
│   │   └── cli/                  # qakit doctor | config | plugins | new | ci | report | run | data | budget
│   └── sut/src/sut/shop/         # [core] one package per application under test
│       ├── app.py                # ShopApp facade: .ui and .api for tests
│       ├── pages/  components/  flows/
│       ├── api/                  # service objects, one per resource
│       ├── models/               # pydantic models, generated from OpenAPI + hand-written
│       └── factories/            # polyfactory and Faker factories
├── plugins/                      # [opt] each folder is a uv workspace member: delete to remove
│   ├── cloud-azure/  cloud-aws/  cloud-gcp/
│   ├── ci-github/  ci-azure-devops/  ci-gitlab/  ci-bitbucket/    # keep one (section 16)
│   ├── browsers-grid/            # BrowserStack, LambdaTest, remote Playwright servers
│   ├── contract-pact/  perf-locust/  security-zap/  a11y-axe/  visual-snapshots/
│   ├── security-ai-pentest/      # Strix adapter, SARIF importer, scope guard, recording proxy
│   ├── db-sql/  messaging-kafka/  email-mailpit/  mobile-appium/
│   ├── tracker-jira/  tracker-azure-boards/                       # IssueTracker (section 19)
│   ├── tms-xray/  tms-testrail/  tms-azure-test-plans/            # TestManagement; others on request (section 19)
│   ├── console-reporter/         # streams live steps to the QA Console (section 20)
│   ├── notify-slack/  notify-teams/  observability-otel/
│   ├── ai-core/                  # LLM gateway, budget ledger, caches, triage, locator healing, bug drafts
│   ├── ai-agents/                # headless coding-agent jobs behind the CodingAgent port (section 17)
│   └── mcp-server/               # `qakit mcp`: the framework's tools for any MCP client (section 17)
├── apps/qa-console/              # [opt] QA Console web app, a uv workspace member (section 20)
│   ├── app/                      # FastAPI: runs, live events, review, bug filing, audit log, optional /mcp
│   ├── templates/  static/       # Jinja2 + HTMX pages; no Node build
│   ├── migrations/               # Alembic
│   └── tests/                    # the console tested with the framework itself
├── tests/                        # [core] product tests: type / app / feature / test_<behaviour>.py
│   ├── conftest.py               # thin: app wiring only
│   ├── ruff.toml                 # extra bans for test code: sleep, raw HTTP, cloud SDKs
│   ├── ui/{e2e,visual,a11y,i18n}/
│   ├── api/{rest,graphql,grpc,websocket,mcp}/
│   ├── contract/{consumer,provider,schema}/
│   ├── integration/{db,messaging,email,cloud}/
│   ├── performance/{load,frontend}/
│   ├── security/{dast,fuzz,authz,headers}/
│   ├── resilience/  data_quality/  mobile/  ai_evals/
│   └── synthetic/                # prod-safe checks for scheduled monitoring
├── framework_tests/              # [core] unit tests for qakit and plugins (no browser, no network)
├── qa_pipeline/                  # [std] agentic manual QA pipeline, a workspace member run as qakit qa (section 18)
├── .agents/                      # [std] canonical agent sources, rendered per agent by `just ai-sync` (section 17)
│   ├── skills/                   #   Agent Skills, one SKILL.md folder each
│   ├── agents/                   #   neutral subagent definitions: role, tools, allowed paths
│   ├── mcp.yaml                  #   MCP servers agents may use: pinned, read-only by default
│   └── mcp.lock                  #   hash of each server's tool definitions
├── .claude/  .codex/  .cursor/  .gemini/  .github/agents/  .mcp.json  opencode.json
│                                 # [std] written by `just ai-sync`, only for the agents enabled in config/ai.yaml
│                                 #   in the template repository, .claude/ also holds the builder kit [repo]
├── .github/                      # [opt, ci-github] workflows/, CODEOWNERS, templates: GitHub reads only here
├── bitbucket-pipelines.yml       # [opt, ci-bitbucket] Bitbucket reads only the repository root
├── docker/                       # [core] Dockerfile + compose.yaml (profiles: sut, deps, grid, perf, security, console)
├── .devcontainer/                # [std]
├── .vscode/  .run/               # [std] editor settings and debug configurations for VS Code and PyCharm
├── demo_app/                     # [opt] small FastAPI app that keeps the template's own CI green
├── docs/                         # [std] Zensical site: architecture, adr/, how-to/, conventions; [repo] blueprint/, progress/
└── tools/                        # [std] report publishing, data janitor, scaffolding, ai_sync renderers
```

**Removing a capability** is a deletion plus a re-sync. Tests that need a removed capability are skipped with a reason, so the build stays green before you tidy their folder.

| To remove | Delete | Then |
| --- | --- | --- |
| AWS and GCP, keeping Azure | `plugins/cloud-aws/`, `plugins/cloud-gcp/` | `just sync` |
| Performance testing | `plugins/perf-locust/`, `tests/performance/load/` | `just sync` |
| Agentic QA pipeline | `qa_pipeline/`, `.agents/skills/qa-*` | `just sync`, then `just ai-sync` |
| Demo app | `demo_app/`, `packages/sut/src/sut/shop/` | Point `config/envs/*.toml` at your own app |
| Three CI vendors, keeping one | The other three of: `plugins/ci-github/` + `.github/`; `plugins/ci-azure-devops/`; `plugins/ci-gitlab/`; `plugins/ci-bitbucket/` + `bitbucket-pipelines.yml` | `just sync`; no other file names a vendor |
| QA Console | `apps/qa-console/`, `plugins/console-reporter/` and the manual-QA files in `config/run-profiles/` | `just sync`; CI lanes keep their profiles, and runs still report to Allure |
| A tracker or test management tool | Its `plugins/tracker-*` or `plugins/tms-*` folder and its block in `config/issue-routing.yaml` | `just sync` |
| AI pentest | `plugins/security-ai-pentest/`, `config/pentest-scope.yaml` | `just sync` |
| Coding-agent jobs | `plugins/ai-agents/` and the `autonomy` block in `config/ai.yaml` | `just sync`; triage, healing and bug drafts keep working |
| The MCP server | `plugins/mcp-server/` | `just sync`; agents keep their skills and `just` recipes |
| All AI | `plugins/ai-core/`, `plugins/ai-agents/`, `plugins/mcp-server/`, `config/ai.yaml` | `just sync`; every test still runs and reports, with no AI notes |

**Naming.** Folder `plugins/cloud-azure` holds distribution `qakit-azure` with import package `qakit_azure`. Test files name the behaviour (`test_guest_checkout.py`), test functions name the outcome (`test_guest_checkout_pays_order`).
