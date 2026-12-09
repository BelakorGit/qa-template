## 17. AI-native layer

The repository is written for two readers, engineers and coding agents. One rule file, a skill library, five subagents and two runtime plugins let any agent write, fix and triage tests the way a senior engineer would. Work that a machine can verify may run unattended under a written autonomy policy; everything else waits for a person.

**Files that teach agents**

| Path | Purpose | Read by |
| --- | --- | --- |
| `AGENTS.md`, plus nested ones in `packages/sut`, `tests/ui`, `tests/api`, `qa_pipeline` | Commands, conventions, definition of done, banned patterns; the nearest file wins | Codex, Copilot, Cursor, Gemini CLI, OpenCode, VS Code and others; Claude Code since 2.1.277 when no `CLAUDE.md` exists |
| `CLAUDE.md`, in the template repository only | Builder notes for Claude Code: it imports `@AGENTS.md`, then says how the template itself is built (section 23, Phase 0.0). Copier leaves it out, so generated projects keep one rule file | Claude Code |
| `.agents/skills/<name>/SKILL.md` | Canonical skill library | Codex, Cursor, OpenCode, Copilot |
| `.claude/skills/` | The same skills for Claude Code, which loads only `.claude/skills/`. `just ai-sync` copies them in and writes only the files it generated, so in the template repository the builder kit's skills sit beside them untouched | Claude Code |
| `.agents/agents/<name>.md` | Neutral subagent definitions: role, prompt, tools, allowed paths | Rendered by `just ai-sync` into `.claude/agents/`, `.github/agents/` and `.opencode/agents/` |
| `.agents/mcp.yaml` | The MCP servers agents may use, pinned and read-only by default (MCP, below) | Rendered into `.mcp.json`, `.codex/config.toml`, `.cursor/mcp.json`, `.gemini/settings.json` and `opencode.json` |

**Skill library**

| Skill | What it does | Guardrail |
| --- | --- | --- |
| `write-ui-test` | Page objects, flows, locator policy, evidence | Runs the new test 3 times green before proposing it |
| `write-api-test` | Service objects, models, the negative-case checklist | Same |
| `add-page-object` | Explores the page with playwright-cli and writes role-based locators | No XPath; honours the `data-testid` contract |
| `heal-failing-test` | Reads Allure agent output, trace and aria snapshot; fixes locators and waits | Never edits assertions or expected values |
| `triage-failures` | Classifies product, test or environment failures and drafts bugs | Drafts only; people file |
| `review-test-code` | Checks conventions, locator policy, markers and import contracts on a branch before a pull request opens | Comments only; never edits |
| `add-plugin` | Scaffolds a workspace member with entry points, settings, health check and tests | Must pass the removal test |
| `perf-scenario`, `a11y-audit`, `security-review` | Guided non-functional work | Respects environment capability flags |
| Allure's skills (`npx skills add allure-framework/skills`) | Sets up and reads Allure Agent Mode | – |

**Subagents for Python.** Playwright's built-in planner, generator and healer agents generate Playwright Test files in TypeScript. For Python, pytest-playwright 0.9 adds `--playwright-debug=cli`, which pauses a test and prints a `python -m playwright cli attach ...` command so an agent can inspect the live browser. The template's own subagents build on that loop; each subagent file names only its skill, its tools and its allowed paths, so the procedure lives in the skill:

1. `test-planner` explores the app with playwright-cli and writes a plan to `specs/`, or takes approved test cases from the QA pipeline.
2. `test-generator` turns an approved plan into pytest code through the `sut` layer, then runs it.
3. `test-healer` reproduces a failure with `--playwright-debug=cli`, picks the intended element by its ref in the page's `"ai"`-mode aria snapshot, takes the locator code from `locator.normalize()`, fixes only locators or waits, and proves the fix with three green runs.
4. `failure-triager` reads `allure agent` output and labels each failure.
5. `reviewer` checks conventions and import contracts with the `review-test-code` skill before a PR opens.

**Browser access for agents.** Coding agents use playwright-cli with its installed skills, which keeps tool schemas and accessibility trees out of the context window. Long-running autonomous loops, such as the QA pipeline's explorer, use Playwright MCP.

**Each AI capability, defined once.** The skill holds the procedure; a subagent or a headless job only loads it, and the cheap one-call version lives in `ai-core`. A fix or an eval applies to every way of running it.

| Capability | Procedure (skill) | One API call | Interactive subagent | Unattended job | Other ways in |
| --- | --- | --- | --- | --- | --- |
| Plan and design tests | QA pipeline `qa-*` skills | Each pipeline stage | `test-planner` | – | `qakit qa run` |
| Write a test | `write-ui-test`, `write-api-test` | – | `test-generator` | `generate_test` | QA pipeline stage 8 |
| Fix a broken locator | `heal-failing-test` | `heal_locator` | `test-healer` | `update_page_object`, after two failed heals | – |
| Triage a failure | `triage-failures` | `triage` | `failure-triager` | – | The MCP `triage` tool |
| Review test code | `review-test-code` | – | `reviewer` | – | The PR lane |
| Draft a bug | `triage-failures`, drafting step | `bug_draft` | – | – | Create bug in the console, the MCP `draft_bug` tool, QA pipeline stage 7 |

**Runtime plugin (`plugins/ai-core`)**

- A model-agnostic gateway on Pydantic AI: the provider is one setting (Anthropic, OpenAI, Azure AI Foundry, Bedrock, Vertex AI or a local model). Every call passes the budget ledger and the caches first (AI spend control, below).
- Failure triage through the `qakit_failure_evidence` hook: classification, root-cause hypothesis and suggested fix, attached to Allure as Markdown. On by default in nightly, opt-in elsewhere.
- Locator healing: at a locator failure the evidence hook has already saved the page's `"ai"`-mode aria snapshot and Playwright's locator code for each interactive ref (section 9). One structured call returns only the ref of the intended element, never a selector; the patcher writes Playwright's code for that ref into the page object on a branch, and the autonomy policy decides whether it ships as a note, a pull request or an auto-merge. A heal that fails verification twice becomes an `update_page_object` agent job (below).
- Offline synthetic data generation (section 13).
- Bug drafts: when a reviewer presses Create bug in the QA Console, the gateway drafts the title, steps to reproduce, expected and actual result from the Allure steps, the error and the logs, on a small and cheap model. The reviewer edits and confirms; nothing is filed without that click (section 20).

**Guardrails**

- AI never sits in the pass/fail path of a deterministic test.
- Every AI change to the repository is made on a branch and must pass deterministic checks. Only the change kinds the autonomy policy names may merge without a person, and healers may change only locators and waits.
- Secrets and personal data are redacted before any model call; aria snapshots are sent instead of full DOM where possible.
- Tickets, web pages, documents and MCP tool output are untrusted input: tool allowlists, read-only tracker tokens and no network beyond the MCP allowlist, following the OWASP Top 10 for Agentic Applications.
- Nothing an outsider wrote starts an agent job: not an issue or pull request comment, a pull request from a fork, a `pull_request_target` run, or an issue handed to a cloud agent before a team member has checked it. Ticket and page text reaches an agent as a data file, never pasted into its prompt; published attacks on AI agents in GitHub Actions and GitLab CI used that path to leak CI secrets.
- Regulated data: ask the provider for zero data retention (Anthropic offers it on the Claude API to organizations it approves) and use only the models it covers; Claude Fable and Mythos models keep data for 30 days unless Anthropic authorizes them under zero data retention.
- Every AI artifact records model, prompt version, tokens and cost; every call and job draws on the monthly budget, and eval suites gate prompt changes.

**Considered and left out.** These newer techniques were weighed and kept out of the default, because each trades repeatability or money for little gain here:

- Runtime self-healing, where a test swaps a locator mid-run and passes anyway: it can pass on a broken page, so heals arrive as reviewed changes instead.
- Natural-language test steps that a model interprets on every run: slow, paid on every run and not repeatable. Models explore, in the QA pipeline's explorer; regression tests replay code.
- Vision-only element finding: aria snapshots and `locator.normalize()` give stable, readable locators for less.
- Model-chosen test selection: pytest-impacted's import graph is free and explainable (section 14).
- Agent-to-agent protocols such as A2A: one runner starts every agent here, so there is no second agent system to talk to.

### Any coding agent

Every agent reads the same rules, skills, subagents and MCP servers, because they live once in `AGENTS.md` and `.agents/`, and `just ai-sync` writes each agent's own files from them. A team lists the agents it uses under `agents.enabled` in `config/ai.yaml`; switching agents changes that list, not the repository.

| Agent | Rules | Skills | Subagents | MCP config | Headless call (adapter in `ai-agents`) |
| --- | --- | --- | --- | --- | --- |
| Claude Code | `AGENTS.md` | `.claude/skills` link | `.claude/agents/` | `.mcp.json` | Claude Agent SDK, or `claude -p --output-format json` |
| Codex CLI | `AGENTS.md` | `.agents/skills` | – | `.codex/config.toml`, loaded for trusted projects only | `codex exec --sandbox workspace-write --json` |
| GitHub Copilot: CLI, cloud agent, VS Code | `AGENTS.md` | `.agents/skills` | `.github/agents/` | `.vscode/mcp.json`; the cloud agent's servers are set in repository settings | `copilot -p … --allow-all-tools --deny-tool …` |
| Cursor CLI | `AGENTS.md` | `.agents/skills` | – | `.cursor/mcp.json` | `agent -p --force --trust --sandbox enabled --output-format json` |
| Gemini CLI | `AGENTS.md` through `context.fileName` | `.gemini/skills`, a copy | – | `.gemini/settings.json` | `gemini -p … --approval-mode auto_edit --output-format json` |
| OpenCode | `AGENTS.md` | `.agents/skills` | `.opencode/agents/` | `opencode.json` | `opencode run` |

- Generated files open with a line saying `just ai-sync` wrote them, and they are committed, so a fresh clone works with no setup. `just ai-sync --check` fails the pre-commit hook and CI when they drift.
- Each agent's renderer is one small file in `tools/ai_sync/`, so when a vendor moves a path the fix is one file. Paths are as of November 2026.
- Every skill step is also a `just` recipe and a `qakit mcp` tool, so an agent without skill support, or a plain shell script, gets the same commands.
- Interactive use needs nothing more. Unattended use goes through the headless adapters below.

### MCP: what agents connect to, and what the framework offers

MCP runs in both directions here. Agents use a short, pinned allowlist of outside servers from `.agents/mcp.yaml`, and the framework publishes its own server, so any MCP client can run tests and read failures through the same guarded functions the CLI uses.

**Servers agents may use** (all optional; read-only unless a row says otherwise)

| Server | Used for | Access |
| --- | --- | --- |
| Playwright MCP 0.0.86 | Exploring pages and checking locators in heal and test-generation jobs; the QA pipeline's explorer | Local; test environments only |
| Chrome DevTools MCP 1.14 | Console, network and performance traces during triage | Local, on demand |
| Atlassian Rovo MCP (generally available) | Jira issues and Confluence pages as context | Remote, OAuth 2.1; an API token for headless runs |
| Azure DevOps MCP | Work items, test plans, pipelines | Remote server (public preview, Entra ID), or the local server for clients that cannot sign in with Entra ID |
| GitHub, GitLab | Pull requests, pipelines, issues | Read-only token |
| Qase MCP (official); TestRail through community servers | Test cases and runs | Qase's hosted server needs its Enterprise plan; the self-run server works on any plan |
| Azure, AWS and Google Cloud MCP servers | Environment diagnostics during triage | Only beside the matching cloud plugin, with a read-only role |
| Grafana, Sentry | Logs, metrics and errors around a failure | Read-only |

Agents never file bugs through a tracker's MCP server. Filing goes through `qakit.defects` (section 19), so every path shares one duplicate check, one routing table, one outbox and the human confirmation.

**The framework's own server: `qakit mcp` (`plugins/mcp-server`)**

It is built on the official MCP Python SDK. Each tool wraps the function the CLI already calls, so no behaviour exists only in MCP.

| Kind | Names | Rule |
| --- | --- | --- |
| Read tools | `list_tests`, `run_status`, `failures`, `failure_evidence`, `similar_failures`, `flaky_report`, `budget_status`, `doctor` | Evidence is redacted before it leaves |
| Action tools | `run_profile`, `triage`, `draft_bug` | Non-production environments only; AI calls draw on the budget |
| Gated tools | `file_bug`, `quarantine` | `file_bug` returns a QA Console link for the human confirmation; `quarantine` opens a pull request |
| Resources | `qakit://rules`, `qakit://profiles/{name}`, `qakit://reports/latest`, `qakit://schemas/{name}` | Read-only |
| Prompts | One per skill, such as `triage-failures` and `heal-failing-test` | For clients without Agent Skills |

- Transports: stdio for local agents (`qakit mcp`); Streamable HTTP at the QA Console's `/mcp`, behind its OIDC sign-in, for cloud agents (off by default).
- Protocol: `qakit mcp` targets revision 2026-07-28, the current one, released in July 2026. It drops sessions and the handshake, so the console's `/mcp` endpoint can run on several replicas behind a plain load balancer, with no sticky sessions. Many outside servers still speak 2025-11-25; the SDK negotiates the version each side supports.
- Pinned versions only, never `@latest`; Renovate proposes the bumps.
- `.agents/mcp.lock` holds a hash of each allowed server's tool definitions. Agent jobs and `qakit doctor` compare it with what the server lists now; a changed description or schema stops the job until a person reviews the change and `just ai-sync --lock` records the new hash. This blocks a rug pull, where a trusted tool is quietly redefined to carry hidden instructions.
- Each skill and agent job names the servers it needs, and the adapter starts the agent with only those: fewer tool schemas in the context and less to attack.
- MCP output is untrusted input: pages, issues and logs can carry prompt injection, so tool output never widens a permission.
- Every MCP call goes to the audit log with caller, tool, an argument hash and cost.
- Headless quirks: `codex exec` cancels MCP tool calls unless approvals are bypassed (an open issue), and Cursor's headless mode needs `--approve-mcps`. Where a headless mode handles MCP poorly, jobs call the `just` recipes instead.

### Headless agent jobs: the framework calls coding agents itself

A coding assistant and a coding agent are the same tool in two modes. In the IDE a person approves each step; in headless mode a script passes the prompt, the allowed tools and the limits, and reads JSON back. Claude Code, Codex, Gemini CLI, Copilot CLI, Cursor and OpenCode all have that mode, so the framework calls them directly and lets them work without a person wherever a machine can check the result.

|  | API calls (`plugins/ai-core`) | Coding-agent jobs (`plugins/ai-agents`) |
| --- | --- | --- |
| What runs | One Pydantic AI call with typed output | A coding agent in headless mode: many turns, file and shell tools |
| Jobs | Triage, locator healing, bug drafts, QA pipeline stages | Generate a test from an approved case, update a page object after a redesign, fix lint or type errors in test code, draft a new adapter |
| Repository access | None; a deterministic patcher applies healed locators | Only a throwaway worktree on its own branch |
| Cost per item | Cents | About $0.45 to $1.11 (section 24) |

A broken locator needs one call and a patch, not an agent. Work escalates to a coding agent only when it spans files.

```python
# plugins/ai-agents/src/qakit_ai_agents/port.py (excerpt)
class CodingAgent(Protocol):
    name: str
    caps: AgentCaps                 # json_output, reports_cost, tool_allowlist, mcp

    def run(self, job: AgentJob) -> AgentResult: ...

@dataclass(frozen=True)
class AgentJob:
    kind: JobKind                   # generate_test | update_page_object | fix_test_code | draft_adapter
    prompt: str                     # rendered from the job's skill
    workdir: Path                   # fresh git worktree on branch ai/<kind>/<id>
    allowed_paths: tuple[str, ...]
    allowed_tools: tuple[str, ...]
    max_turns: int
    max_usd: Decimal                # reserved in the budget ledger before the run starts
    timeout: timedelta

@dataclass(frozen=True)
class AgentResult:
    status: Literal["done", "capped", "failed", "timed_out"]
    diff: str
    cost_usd: Decimal | None        # None when the agent reports no cost; the ledger estimates it
    transcript: Path
```

| Adapter | How it runs headless | Limits the agent enforces itself |
| --- | --- | --- |
| `claude` (default) | Claude Agent SDK for Python | `max_turns` and `max_budget_usd`; a capped run ends as `error_max_turns` or `error_max_budget_usd` |
| `codex` | `codex exec --sandbox workspace-write --json` | Sandbox: writes only inside the workspace; network off unless the job's config turns it on |
| `gemini` | `gemini -p … --approval-mode auto_edit --output-format json` | Approval mode `auto_edit` approves edit tools only |
| `copilot` | `copilot -p … --allow-all-tools --deny-tool …` | Deny rules, which still apply under `--allow-all-tools` |
| `cursor` | `agent -p --force --trust --sandbox enabled --output-format json` | Its sandbox mode |
| `opencode` | `opencode run`, with permissions from the generated `opencode.json` | Allow and deny patterns |
| `cli` | A command template in `config/ai.yaml`, for any other agent | None; the runner's limits apply |

An agent's own cost figure is a client-side estimate that can pass its cap, so every job also holds a ledger reservation with headroom. Cloud agents fit the same flow from the other end: an issue assigned to Copilot's cloud agent comes back as a pull request, which meets the same checks.

**A job from start to finish**

1. Trigger: a heal that failed verification twice, an approved case marked `automation: candidate`, a schedule, or `just agent <kind> <target>`.
2. Reserve: the ledger reserves `max_usd`; the job does not start if the month or the feature's share cannot cover it.
3. Isolate: a fresh worktree in the runner container, with no production credentials and network only to the model API, the test environment and package mirrors. The agent's process holds no Git, CI or tracker write token; the runner pushes the diff only after step 5 passes.
4. Run: the adapter starts the agent with the nearest `AGENTS.md` and the job's skill inside the prompt itself, so a job never depends on an agent's own file discovery (Claude Code, for one, reads `AGENTS.md` only when no `CLAUDE.md` exists), plus the tool allowlist, the caps and the timeout.
5. Verify, with no model involved: changed files stay inside `allowed_paths`; Gitleaks finds no secret in the diff or the transcript; for heal and update jobs an AST check confirms that no assertion or expected value changed; a generated test carries the `tms` ID of an approved case, so agents add the coverage that was asked for and no more; `just check` passes; the affected tests pass three times in a row.
6. Deliver at the job's autonomy level. A failed check produces a report, never a push.
7. Record: the ledger settles the real cost, and the diff, transcript and cost go to Allure, the QA Console and the audit log.

**Autonomy levels** (one per job kind)

| Level | What happens | Default for |
| --- | --- | --- |
| `auto` | Acts without changing the repository | Triage notes, linking known issues |
| `pull_request` | Opens a pull request; a person merges it | Every job kind that changes code, to start with |
| `auto_merge` | Opens a pull request that merges itself once every required check passes and CODEOWNERS lets the bot own those paths; on a Git host without auto-merge it falls back to `pull_request` | Healed locators in `pages/` and `components/`, once about 20 have merged cleanly; at most 10 a day |
| `suggest` | Writes a patch or a note into the report; pushes nothing | Fixes to framework code |
| `human` | Waits for a person in the QA Console | Filing a bug |

```yaml
# config/ai.yaml (excerpt): who may act without a person
autonomy:
  kill_switch: false             # or QAKIT_AI_OFF=1, or the QA Console toggle: every job stops
  heal_locator:       { level: pull_request, max_per_day: 10,   # raise to auto_merge after ~20 clean merges
                        paths: ["packages/sut/**/pages/**", "packages/sut/**/components/**"] }
  generate_test:      { level: pull_request }
  update_page_object: { level: pull_request }
  quarantine_flaky:   { level: pull_request }
  triage:             { level: auto }
  file_bug:           { level: human }
  fix_framework:      { level: suggest }
```

Unattended jobs use an API key from the AI budget workspace, not a person's seat, so the provider limit applies and every job's cost lands in the ledger. Principle 11 now reads accordingly: a person or a written policy approves, and assertions still decide.

### AI spend control: a monthly limit that holds

Set one number, `budget.monthly_usd` in `config/ai.yaml`, and three independent layers keep spend under it. When the money runs out, AI features switch off and every test still runs.

| Layer | Where | What it does |
| --- | --- | --- |
| 1. Provider limit | A dedicated workspace in the Claude Console, with a monthly spend limit equal to the budget; only qakit holds its API keys | The provider refuses requests past the limit, whatever the code does |
| 2. Budget ledger | `plugins/ai-core`, in front of every model call and agent job | Reserves the worst-case cost before a call, refuses it if the month or the feature's share would overrun, and settles the real cost afterwards |
| 3. Per-call caps | `max_tokens` on every call; `max_turns` and `max_budget_usd` on agent jobs; `per_run_usd` per CI run | Keeps each worst case small, so reservations stay close to real spend |

The provider checks workspace and organization limits on every request. The default workspace cannot carry a limit, so the template uses its own. Setting limits through the Admin API is still an early-access preview, so the limit is set once by hand and `qakit doctor` reminds you to check it. For another provider, use its project budget where one exists, or put a LiteLLM proxy with a budget on its virtual key in front.

**How the ledger decides**

```python
# plugins/ai-core/src/qakit_ai_core/budget.py (excerpt)
async def call(feature: str, req: LlmRequest) -> LlmResponse:
    if hit := await result_cache.get(req.cache_key):     # the same failure seen before: $0
        return hit
    worst = prices.worst_case(req)                       # full input, max_tokens out, no cache hit
    async with ledger.reserve(feature, worst) as hold:   # raises BudgetExhausted
        resp = await provider.call(req)
        await hold.settle(prices.actual(resp.usage))     # cache reads and writes priced separately
    await result_cache.put(req.cache_key, resp)
    return resp
```

- Prices come from `genai-prices`, which prices input, output, cache-read and cache-write tokens from a provider's usage block. Its table is not guaranteed exact, so `config/ai.yaml` can override any price, and a monthly job compares the ledger with the provider's cost report.
- The ledger is a small port with three adapters: `local` (SQLite on one machine), `postgres` (with the QA Console; one row lock per reservation) and `blob` (one object updated with conditional writes through the kernel's `BlobStore`, for CI without the console).
- Shares keep one feature from starving the others; `reserve` is the pool any feature may borrow from once its own share is spent. The month resets on `reset_day`, and alerts go out at 50%, 80% and 100% through the notifier plugins and as a CI annotation.
- When the money runs out, `on_exhausted: disable_ai` skips AI work with a visible skipped-by-budget note, and `cheaper_model` moves every feature to the cheapest configured model until the hard limit. Tests run either way.
- Pentest engines call their model themselves, so each run reserves its whole `llm_budget_usd` before it starts and uses a key from the same workspace.

**Caching, so the same work is not paid for twice**

| Technique | How | Effect |
| --- | --- | --- |
| Prompt caching | Stable prefix first (system prompt, rules, schemas, tool list), the failure last; a 5-minute cache for CI bursts, a 1-hour cache for pipeline runs | Cached input costs 5% of the input price on Sonnet and Opus 5.5 (10% on Haiku); writing it costs 1.25 times the input price for 5 minutes, 2 times for an hour |
| Result cache | Key = failure fingerprint + prompt version + model + evidence hash, kept 30 days in the ledger's store | A known failure seen again costs nothing |
| Batch API | Nightly triage and QA pipeline stages that can wait | Half price, and it combines with caching |
| Model routing | Haiku first for triage, drafts and summaries; Sonnet when Haiku is unsure, and for healing and the QA pipeline; Opus only on explicit escalation. Pydantic Evals guard each choice | Most calls run on the cheaper models |
| Smaller evidence | The failing step's aria snapshot and a log window, not the whole page and log | Fewer input tokens per call |
| Effort level | Set `effort` on every call: `low` for triage, drafts and classification, `medium` for healing and QA pipeline stages. Sonnet 5.5 defaults to `high` with adaptive thinking, and Haiku 5.5 to `medium` | Output tokens stay near the estimates in section 24; Pydantic Evals decide whether a lower level is good enough |

```yaml
# config/ai.yaml (excerpt): the whole AI setup in one file, sized for the Team in section 24
budget:
  monthly_usd: 200             # equal to the provider workspace limit
  reset_day: 1
  per_run_usd: 5
  alert_at: [0.5, 0.8, 1.0]
  on_exhausted: disable_ai     # or cheaper_model
  ledger: postgres             # local | postgres | blob
  shares: { runtime: 0.08, qa_pipeline: 0.08, agent_jobs: 0.24, pentest: 0.45, reserve: 0.15 }
models:
  default:     { model: anthropic:claude-sonnet-5-5, effort: medium }
  triage:      { model: anthropic:claude-haiku-5-5, escalate_to: anthropic:claude-sonnet-5-5, effort: low }
  bug_draft:   { model: anthropic:claude-haiku-5-5, effort: low }
  escalate:    anthropic:claude-opus-5-5
  qa_pipeline: { model: anthropic:claude-sonnet-5-5, effort: medium, cache_ttl: 1h, batch: true }
cache: { prompt_ttl: 5m, results: true, results_ttl_days: 30 }
agents: { enabled: [claude], default: claude }
autonomy: { ... }              # see headless agent jobs, above
```

`qakit budget` shows the month so far by feature, and the `budget_status` MCP tool gives agents the same view. For the Team in section 24, caching, the Batch API, Haiku-first triage and the lite QA pipeline cut API spend outside pentesting from about $128 to $56 a month.
