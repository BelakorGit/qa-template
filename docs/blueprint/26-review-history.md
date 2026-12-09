## 26. Review history

Five reviews shaped this blueprint. Each lists what changed and why; every change is already applied in the sections above, so this part is a record, not a to-do list.

### Complexity and modularity review

Every part was checked against two questions: would a smaller design do the same job, and can the part be deleted without touching anything else? Twelve changes came out of it, all applied in the sections above, and the removal matrix covers each new plugin.

| # | Area | Before | Now | Why |
| --- | --- | --- | --- | --- |
| 1 | QA Console front end | React 19 single-page app with Vite and TanStack Query | Server-rendered Jinja2 pages with HTMX and server-sent events | Forms, tables and a live log need no single-page app: one language, one build, one image |
| 2 | Tracker sign-in | Every reviewer signs in to the tracker | A service account files the bug and records the reviewer; per-user OAuth is a switch | Most teams need no OAuth app per tracker, and the audit trail stays |
| 3 | AI plugins | `ai-core` held calls, healing and everything else | `ai-core` for API calls, `ai-agents` for coding-agent jobs, `mcp-server` for MCP | Each deletes alone; a team that wants only triage keeps one plugin |
| 4 | CI port | One `CiProvider` with five duties | `CiContext`, `CiReporter` and `CiTrigger` | A vendor plugin implements only what its vendor supports |
| 5 | Lanes and run profiles | Two ways to say what runs | A lane is a run profile plus a trigger and a gate | CI and the QA Console run the same reviewed files |
| 6 | Bug filing | Console, pipeline and skill each filed bugs | One `qakit.defects` module behind all of them, MCP included | One duplicate rule, one outbox, one place to test |
| 7 | AI pentest | Three engine adapters | A Strix adapter plus a SARIF importer | One adapter to maintain; other engines arrive as reports |
| 8 | Tracker and TMS adapters | Eight maintained adapters | Five maintained; the rest built on request against the port's contract tests | Upkeep follows real use |
| 9 | Tool choices | DeepEval or Pydantic Evals; pandera or Great Expectations | Pydantic Evals and pandera | Two options double the docs and CI; a later switch stays inside one folder |
| 10 | Type checking | ty as a non-blocking CI preview | ty opt-in; pyright stays the gate | A beta tool should not add noise to every PR |
| 11 | QA pipeline | Ten stages for every story | `lite` (four stages) by default; `full` for high-risk work | Most stories need cases and automation, not a plan and a summary report |
| 12 | AI settings | Models and budgets spread over `pipeline.yaml`, plugin settings and the pentest scope | One `config/ai.yaml` for budget, models, caching, agents and autonomy | One file to review for every AI setting |

**Kept on purpose**, though they look heavy: the plugin kernel with entry points, because it is what makes delete-to-remove work; the outbox for tracker writes, because a retry must never file a second bug; and Copier, because derived projects need template updates.

### Research review, 27 Nov 2026

Every section was checked again against current tools, prices and published security findings. Most of the blueprint held up; ten changes came out of the check, all applied in the sections above.

| # | Area | Change | Why |
| --- | --- | --- | --- |
| 1 | Dependencies | A seven-day release cooldown in uv, npm and Renovate (section 22) | Most malicious releases are found and pulled within days, and Renovate's own delay does not reach transitive dependencies |
| 2 | CI workflows | zizmor beside actionlint, `persist-credentials: false`, superseded PR runs cancelled (section 16) | Catches workflow injection and token leaks, and stops paying for runs nobody will read |
| 3 | Agent jobs | No trigger from outsider text, no write token inside the agent, Gitleaks on every diff and transcript (section 17) | Prompt injection through issues and pull requests has been shown to make AI agents in CI leak secrets |
| 4 | MCP | Tool definitions pinned by hash in `.agents/mcp.lock`, servers listed per job, `qakit mcp` on revision 2026-07-28 (section 17) | Blocks a quietly redefined tool, trims context, and lets the console scale without sticky sessions |
| 5 | AI cost | `effort` set on every model call (section 17) | Sonnet 5.5 defaults to high effort with adaptive thinking, which writes more output tokens than the estimates assume |
| 6 | Privacy | Zero data retention for regulated data (section 17) | Some models keep prompts and outputs for 30 days |
| 7 | Observability | Optional OpenTelemetry GenAI spans with a pinned convention version (section 15) | The `gen_ai.*` conventions are still in Development status |
| 8 | PR lane | Opt-in impact selection with pytest-impacted (section 14) | A framework change runs the tests it touches before merge, without a full run |
| 9 | CI cost | arm64 and `ubuntu-slim` runners where they fit (section 24) | $0.005 and $0.002 a minute on GitHub, against $0.006 |
| 10 | Risk | Young dependencies listed with their fallbacks (section 22) | No small or fast-moving project can block the template |

Checked and still right: visual tests in Python need a plugin, because `toHaveScreenshot` exists only in the JavaScript test runner; Playwright's planner, generator and healer agents still write TypeScript tests; playwright-cli stays the cheaper browser tool for coding agents; ty is still in beta; and GitHub's $0.006 Linux rate still holds.

### Usability review, 28 Nov 2026

A second pass followed each role through a working day and asked what still took too long or needed someone else's help. Thirteen changes came out of it, all applied in the sections above; none needs a paid service.

| # | Who | What was missing | Change |
| --- | --- | --- | --- |
| 1 | Everyone | One starting point per role | A role map in section 0 |
| 2 | Manual testers | A place to run manual-only cases without a test management tool | Manual runs in the console, with results in the same Allure report (section 20) |
| 3 | Manual testers | Test data without waiting for someone to create it | Data recipes: reviewed, one-button test data with automatic cleanup (section 20) |
| 4 | Manual testers | One decision for many failures with the same cause | Failures grouped by error signature, one decision per group, keyboard shortcuts (section 20) |
| 5 | Manual testers | A quick flakiness check before filing | Run again: one re-run shown beside the original failure (section 20) |
| 6 | Manual testers | Evidence a non-developer can read | Plain words first: docstrings, business steps, step screenshots and a two-sentence AI summary (sections 9, 15 and 20) |
| 7 | Manual testers | A console usable by keyboard and screen reader, in the team's language | WCAG 2.2 AA checks on every screen, keyboard-only tests and one message catalog (section 20) |
| 8 | Small teams | Console sign-in without a company identity provider | GitHub and GitLab sign-in (section 20) |
| 9 | Automation QAs | A start that is not copy-paste | `just new` scaffolding and `just record` with Playwright's recorder (section 14) |
| 10 | Automation QAs | Fast debugging, and a way to replay CI failures | `just debug`, `just trace`, `just watch` and a reproduce command on every failure (sections 14 and 15) |
| 11 | Automation QAs | Editor setup | VS Code and PyCharm files in the repository (section 14) |
| 12 | Everyone | Setup on Windows and behind company proxies | Windows support and proxy checks in `just doctor` (section 0) |
| 13 | Everyone | Docs that separate learning, doing and looking up | Diátaxis structure, with reference generated from docstrings (section 22) |

The only new running cost is storage: step screenshots make on-demand evidence larger, and they follow the console's retention setting.

### Final review, 28 Nov 2026

Before any code is written, the whole blueprint was read again against four questions: is anything built twice, does it still serve the original goal of one pipeline for automated and manual QA, is its AI current, and does an automation QA still work the way pytest and Playwright users already do? Fourteen changes came out of it, all applied in the sections above; none adds a paid service.

| # | Question | What the review found | Change |
| --- | --- | --- | --- |
| 1 | Built twice? | Three command lines: `just`, `qakit` and the QA pipeline's own `qa` | The pipeline's commands become `qakit qa`; `just` stays as optional shortcuts that print what they run (sections 14 and 18) |
| 2 | Built twice? | Lanes were described as `just` recipes in some places and as run profiles in others | A lane is a run profile everywhere, ADR 0011 and the roadmap included (section 16) |
| 3 | Built twice? | "Fingerprint" and "error signature" named one idea twice, and the bug check keyed on the test ID, so one cause failing 30 tests could become 30 bugs | Two defined keys: the signature groups failures and matches bugs, and the fingerprint follows one test across runs (section 15) |
| 4 | Built twice? | Each AI capability was described in up to four places, and a review skill was referred to but never defined | One table: skills hold the procedure, and subagents and jobs only load them; `review-test-code` added (section 17) |
| 5 | Built twice? | The QA pipeline had its own manual execution (`run-assistant`, `runs/`) and its own bug drafting beside the console's | Manual cases run in the console's Manual runs, and bugs are drafted by the one `bug_draft` function and confirmed in the console (section 18) |
| 6 | Built twice? | Leftovers outside the design: an `allure-testops` launch feature, self-hosted ReportPortal, and three on-request adapters drawn as plugins in the architecture diagram | Removed; Allure TestOps, Zephyr and Qase stay adapters built on request (sections 4, 15, 19 and 24) |
| 7 | Original goal? | No single view of the path from story to release | "One pipeline from story to release", with the IDs that join each step (section 1) |
| 8 | Original goal? | `qa_pipeline/` was not a uv workspace member, so its code could not be installed as written | Listed as a member by name; uv skips it once the folder is deleted, checked with uv 0.13.10 (sections 5 and 6) |
| 9 | Original goal? | The QA pipeline's output stopped at files | Its `preparer` writes a manual run profile and the data recipes the cases need, so a story's cases appear in the console when their pull request merges (sections 18 and 20) |
| 10 | Current AI? | Healing let the model write locator code | The model picks an element by ref from an `"ai"`-mode aria snapshot, and Playwright's `normalize()` writes the locator (Playwright 1.64 and 1.65; sections 9 and 17) |
| 11 | Current AI? | Products now expose tools to agents, through MCP servers and WebMCP, and the template had no place to test them | Tested like APIs in `tests/api/mcp`, through the MCP SDK client and `page.webmcp` (section 10) |
| 12 | Current AI? | Headless jobs relied on each agent finding `AGENTS.md` itself, and nothing limited bulk test generation | Jobs carry the rules and the skill in the prompt, and a generated test must name its approved case (section 17) |
| 13 | Automation workflow? | The lint rules would flag every `assert` and every literal status code in tests | `tests/ruff.toml` ignores S101 and PLR2004 for test code only, checked with ruff 0.16 (section 22) |
| 14 | Automation workflow? | Nothing said that plain pytest works, and `just` needed a different installer on each OS | Plain pytest and IDE runs work unchanged, and `just` installs with `uv tool install rust-just` (sections 0 and 14) |

**What stays the same for an automation QA**

| You already | Here |
| --- | --- |
| Write pytest functions with fixtures, markers and `parametrize` | The same; `shop` is one more fixture |
| Use Playwright's sync API, locators and `expect` | The same, with page objects and flows as their homes |
| Run `pytest` from a terminal or the IDE | The same; `just` recipes are shortcuts that print the pytest command |
| Debug with the Inspector, codegen and the trace viewer | The same tools, one command each |
| Read Allure reports | The same, with fuller evidence on every failure |
| Review pull requests | Agent pull requests arrive the same way and pass the same checks |

Everything else (AI, agent jobs, the QA Console and the QA pipeline) switches on separately and can be deleted without touching a test.

**Kept on purpose.** `just`, `qakit` and `qakit mcp` stay as three doors to the same functions, because people, CI and agents each need one. The MCP server keeps two transports, stdio and HTTP, for local and cloud agents. `ai-core` and `ai-agents` stay separate plugins, so a team that wants only triage keeps one.

**Checked and still right.** Claude Code has read `AGENTS.md` natively since 2.1.277 when no `CLAUDE.md` exists. Playwright's Test Agents still generate TypeScript only, so the Python subagents stay. Pydantic AI and pytest-playwright moved to 2.77 and 0.10, now in section 3.

### Claude workspace review, 7 Dec 2026

Claude Code will write this template, so the blueprint was read again for what Claude needs to build it reliably and check its own work, against the Claude Code documentation as of 7 Dec 2026. Six changes came out of it, all applied above; only the fourth reaches a generated project, and only in how its Claude Code skills folder is filled.

| # | Change | Why | Where |
| --- | --- | --- | --- |
| 1 | Phase 0.0: an empty repository with Claude Code configured before any framework code | A rule that lives only in a prompt is followed most of the time, not every time | Section 23 |
| 2 | Five builder subagents, six workflow skills, eight tested hooks and a commit gate | The writer never grades its own work, and scripts decide what is done | Section 23 |
| 3 | `CLAUDE.md` in the template repository only, importing `AGENTS.md` | Builder notes stay out of generated projects, and conventions stay in one file | Sections 5 and 17 |
| 4 | `just ai-sync` copies skills into `.claude/skills/` and writes only its own files, instead of linking the folder | The builder kit and the product kit share `.claude/`, with one behaviour on every OS | Section 17 |
| 5 | The assertion check is defined once: in the commit gate first, then as the agent-job verification in phase 5 | One check, one implementation | Section 23 |
| 6 | ADR 0023, builder-kit tests, a maintainer row in Find your part, and ten phases in the roadmap | Records and entry points follow the change | Sections 0, 22 and 23 |
