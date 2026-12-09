## 3. Technology stack

The core is Python 3.14, uv, pytest 9.2, Playwright 1.65 and Allure Report 3. Every other tool serves one test type and lives in a plugin, so it can be swapped without touching tests.

| Concern | Choice (checked 23–26 Nov 2026) | Why this one |
| --- | --- | --- |
| Language | Python 3.14 in `.python-version`, `requires-python = ">=3.12"`; 3.15 in a non-blocking CI lane | 3.15.0 shipped on 9 Oct 2026; make it the default once every plugin's dependencies publish 3.15 wheels |
| Packaging | uv workspace, one `uv.lock` | Members are globbed folders, which is what makes delete-to-remove work (section 6) |
| Runner | pytest 9.2: native `[tool.pytest]` TOML, `strict = true`, built-in `subtests` | Strict mode turns on strict config, markers, parametrization IDs and xfail; subtests give soft assertions with no extra plugin |
| UI | Playwright for Python 1.65 + pytest-playwright 0.10, sync API | `pytest-playwright-asyncio` only where a test truly needs async; `--playwright-debug=cli` lets an agent attach to a paused test browser |
| HTTP | `httpx2` behind the `qakit.http` adapter | HTTPX's stable line has not shipped since 0.28.1 (Dec 2024); Pydantic now stewards its continuation as httpx2. The adapter confines any future switch to one module |
| Models and config | pydantic v2, pydantic-settings | Typed validation everywhere; settings sources for env, dotenv, TOML, Azure Key Vault, AWS Secrets Manager and Google Secret Manager |
| Reporting | allure-pytest → Allure Report 3 (3.12+ for agent mode) | Quality gates, JSONL history, known-issue resolutions, environments, agent-readable output |
| Test management and trackers | Jira Cloud REST v3, Azure Boards REST (Microsoft Entra ID OAuth), Xray, Zephyr, TestRail API v2 + trcli, Azure Test Plans, Qase, Testmo | Two ports, one for bugs and one for test cases; each tool is its own deletable plugin, and five are maintained (section 19). Entra ID because Azure DevOps OAuth takes no new apps and retires in 2026 |
| Parallelism and stability | pytest-xdist, pytest-split, pytest-rerunfailures, pytest-timeout, pytest-randomly | Local parallelism, CI sharding by duration, targeted reruns, hard timeouts, order randomization |
| Assertions and data | dirty-equals, inline-snapshot, polyfactory, Faker, Hypothesis | Flexible matchers, reviewable snapshots, factories generated from pydantic models, property-based inputs |
| Contract | Pact Python v3 (Rust core, V4 spec) + Pact Broker; Schemathesis; oasdiff | Consumer-driven contracts, schema conformance and fuzzing, OpenAPI breaking-change diffs |
| Performance | Locust 2.47 (Python 3.11+) | Python-native load tests that reuse SUT models; run locally, distributed, or on Azure Load Testing |
| Security | OWASP ZAP (Docker), Schemathesis, Semgrep, pip-audit, Gitleaks, zizmor | DAST, API fuzzing, SAST, supply-chain and workflow checks |
| AI pentest | Strix 1.7 in its own container behind a recording proxy; other engines' reports imported as SARIF | Agents that report only findings they can prove with a working request; one maintained adapter plus a SARIF importer, so another engine needs little or no code |
| Accessibility | axe-core (pinned, injected by the `a11y-axe` plugin), Playwright aria snapshots | WCAG rule scans plus structural assertions, no dependency on small wrapper packages |
| Visual | `pytest-playwright-visual-snapshot` 0.5.1, run inside the pinned Playwright image | Playwright's `toHaveScreenshot` exists only in the JavaScript test runner |
| Mobile (optional) | Appium 3 + Appium Python Client 6.1 (Selenium 4.37+, Python 3.10+) | Only for native apps; mobile web stays on Playwright device emulation |
| Test infrastructure | Docker Compose profiles, testcontainers, Toxiproxy, Mailpit, WireMock | Hermetic dependencies, fault injection, email capture, HTTP stubs |
| Code quality | ruff, pyright (strict for core and plugins), import-linter, deptry, prek | ty is still beta (0.0.108), so it is opt-in and stays out of CI until it leaves beta; prek is a drop-in Rust pre-commit already used by CPython |
| Tasks and templating | just, Copier | Short commands over qakit and pytest, and just itself installs through uv; Copier generates trimmed projects and pulls later template updates into them |
| CI | GitHub Actions, Azure Pipelines, GitLab CI/CD or Bitbucket Pipelines: one plugin each, keep one | A lane is a run profile that two generic recipes run, so vendor YAML is a thin shim and no vendor depends on another |
| Docs | Zensical | Material for MkDocs is in maintenance mode and its authors moved new work to Zensical |
| AI tooling | `AGENTS.md`, Agent Skills, playwright-cli, Playwright MCP, Pydantic AI 2.77, Pydantic Evals, genai-prices | Open standards under the Agentic AI Foundation; model-agnostic agents with MCP, tool approval and evals |
| Coding agents | Claude Agent SDK (default), Codex CLI, Gemini CLI, Copilot CLI, Cursor CLI, OpenCode | Each runs headless with JSON output; one `CodingAgent` port lets a team keep the agent it already pays for (section 17) |
| MCP | MCP Python SDK 2.3 for `qakit mcp`; Playwright MCP 0.0.86, Chrome DevTools MCP 1.14 | One agent-facing interface: any MCP client runs tests, reads failures and drafts bugs through the same guarded tools |
| QA Console | FastAPI 0.165, SQLAlchemy 2.1 + Alembic 1.20, PostgreSQL, procrastinate 3.12, server-sent events, Authlib; Jinja2 templates + HTMX, no Node build | One deployable app. The job queue and live updates both run on PostgreSQL, so there is no Redis, message broker or JavaScript build to operate |

Versions were checked against PyPI and vendor docs listed in section 25. Renovate keeps them current (section 22).
