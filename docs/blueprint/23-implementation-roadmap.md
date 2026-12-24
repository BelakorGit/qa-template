## 23. Implementation roadmap

Build the template in ten phases; a phase is done only when its gate, on the right of each row, can be checked by running something. Phase 0.0 writes no framework code: it sets up the Claude Code workspace that builds the rest, described at the end of this section.

> Diagram (roadmap · 10 phases, each with its exit gate): see the live doc at https://claude.ai/artifact/BxWDTBXro5TKWBvp4tM71v

Phase 0.0 comes first and alone, and a person commits it by hand. Phases 0 to 3 are then strictly sequential. After phase 3, phases 4, 5 and 6 can run in parallel: phase 6 needs only the ports from phase 3 and the lanes from phase 2, and it gains AI bug drafts once phase 5 lands. Phase 7 reuses the skill and agent plumbing from phase 5, and phase 8 packages everything for reuse.

Phases 0 to 3 already produce a usable, free template. Every later phase adds modules that a team switches on when it needs them, so they can wait. The developer tooling from the usability review (scaffolding, the recorder, debug, watch and reproduce commands, editor files) ships with the core in phases 0 to 3; manual runs, data recipes and the review-queue changes ship with the QA Console in phase 6. The final review's changes follow their parts: the test lint defaults in phase 0, the shared failure signature in phase 2, ref-based healing and the one-definition rule for AI capabilities in phase 5, and the qakit qa commands with the console hand-off in phase 7.

### Phase 0.0: an empty repository with Claude Code fully configured

Claude Code writes this template, so the first commit holds no framework code: it holds the workspace that makes Claude build everything else the way this blueprint says. A person builds this phase with Claude in an ordinary session, reviews it and commits it by hand. From then on its guards apply to every change, changes to the guards included.

Every rule in this document lands in one of three places. What must always hold becomes a check the harness runs every time: a hook, a permission rule or the sandbox. What needs judgment becomes a review by a subagent that never saw the code being written. Only what Claude can't find in the repository becomes context it reads (`CLAUDE.md`, path rules and skills), because instructions shape what Claude tries but don't bind it.

**Six rules for the build**

1. Scripts decide what is done. The commit gate, the tests, CI and branch protection decide, and a model's summary never does: principle 11 and ADR 0008, applied to the builder.
2. The writer never grades its own work. Tests are written from the acceptance checks before the code, by an agent that may edit only tests. Reviewers see the diff, the task and the rules, never the reasoning behind the code.
3. One task, one session, one commit. Work comes from a written plan, state lives in files in the repository, and `/clear` starts the next task.
4. Every check leaves a record tied to the exact diff it checked, and any later edit makes that record stale.
5. The files that define "green" are out of the agent's reach: every change to them needs a person to approve it and a code owner to merge it.
6. Hooks are the fast lane and CI is the gate of record. Each hook check is also a `just` recipe that CI runs, so nothing depends on a hook having run on someone's machine.

**What the first commit contains**

```text
qa-template/
├── CLAUDE.md                     # builder notes for Claude Code; imports @AGENTS.md
├── AGENTS.md                     # how code here is written: commands, conventions, bans
├── REVIEW.md                     # what reviewers flag and never flag, and at what severity
├── justfile                      # setup · check-fast · check · verify · hooks-test · blueprint-sync
├── pyproject.toml                # workspace root; ruff and pyright settings
├── docs/
│   ├── blueprint/                # this document, one file per section; README.md is the index
│   ├── adr/                      # decision records (MADR)
│   └── progress/
│       ├── PLAN.md               # phases → tasks: blueprint sections, acceptance checks, allowed paths
│       ├── LOG.md                # one line per finished task, with its evidence
│       └── tasks/                # one file per task: plan, tests, review log, status
├── .claude/
│   ├── settings.json             # permissions, sandbox, hooks, plugin, environment (committed)
│   ├── rules/                    # path rules: which blueprint sections and checks apply where
│   ├── agents/                   # the five builder subagents
│   ├── skills/                   # implement-task · review · phase-gate · fix-ci · new-adr · learn
│   ├── hooks/                    # Python hook scripts, policy.toml and their tests
│   └── schemas/record.schema.json   # the shape of every review and verify record
├── .github/
│   ├── CODEOWNERS                # the files that define "green" need the maintainer
│   └── workflows/claude-config.yml  # runs the hook tests and lints the Claude config
└── .gitignore                    # .claude/settings.local.json, .claude/state/
```

The builder kit is `CLAUDE.md`, `REVIEW.md`, `docs/blueprint/`, `docs/progress/`, the builder files in `.claude/` and `claude-config.yml`. Copier leaves all of it out of generated projects; the rest grows into the template phase by phase.

**`CLAUDE.md`: short, and only what Claude can't find.** It stays well under 200 lines and imports `AGENTS.md`, so conventions live in one file that every agent reads. `AGENTS.md` says how code here is written and ships with the template; `CLAUDE.md` says how the template itself is built and stays in this repository.

```markdown
# Building the QA template
@AGENTS.md

The spec is docs/blueprint/ (README.md is the index). When the code and the blueprint
disagree, stop and propose an ADR with /new-adr; never deviate silently.

## How work flows
- Work comes from docs/progress/PLAN.md, one task per session: /implement-task <id>.
- Write the plan into the task file first. A person approves it before any code.
- The test-writer subagent writes the tests, and you don't edit them. If one is wrong,
  send it back to the test-writer with the reason.
- Before using a library API, check the installed package or its official docs,
  and name the version in the plan.
- Done means the commit gate accepted the commit. Report commands and results, not a summary.

## Commands
- just check-fast: format, lint and types on changed files, in seconds
- just verify: static checks, then the task's tests three times in random order
- just check: what CI runs
- uv add needs a person; new dependencies follow the cooldown in section 22

## Review findings
Fix blockers and majors, log minors in the task file, and never fix style: ruff owns it.
After two failed attempts at the same fix, stop and mark the task BLOCKED with what you tried.
```

**`REVIEW.md`: one rubric for every reviewer.** The builder's reviewers apply it, and so does the managed Code Review service on Team and Enterprise plans, which reads it from the protected default branch and never from the pull request under review. The local `/code-review` command reads `CLAUDE.md` instead, which is why the house rules live in `AGENTS.md`.

```markdown
# Review instructions
## Severity
- Blocker: wrong behaviour, a broken blueprint rule (cite the section), a leaked secret,
  or a test that cannot fail.
- Major: an edge case the acceptance checks name but no test covers, a swallowed error,
  or a test that asserts too little.
- Minor: anything else worth a note.
## Do not report
- Style, formatting, lint and types: ruff, pyright and CI own them.
- Cases that no acceptance check or blueprint rule asks for.
## Always check
- Each acceptance check has a test that fails without the change.
- New code sits in the layer and home that sections 5, 6 and 8 give it.
- Every claim about behaviour cites a file and line.
```

**Path rules (`.claude/rules/`)** load only when Claude works on matching files, so each area of the code brings its own part of the spec.

| Rule file | Loads for | It points Claude to |
| --- | --- | --- |
| `kernel.md` | `packages/qakit/**` | Sections 2, 6 and 7: no cloud, AI or load-testing SDK in core, pyright strict, 90% coverage |
| `plugins.md` | `plugins/**` | Section 6 and the plugin's own section: entry points only, and the removal test must pass |
| `tests.md` | `tests/**`, `packages/sut/**` | Sections 8 to 10: arrange by API, role locators, no sleeps, assertions only in tests; from phase 5 the `write-ui-test` and `write-api-test` skills take over |
| `ci.md` | `.github/**`, `plugins/ci-*/**` | Section 16: lanes call recipes, actions are pinned, zizmor runs, agent jobs never hold a write token |
| `ai.md` | `plugins/ai-*/**`, `qa_pipeline/**` | Sections 17 and 18: AI never decides pass or fail, untrusted text is data, every call goes through the budget ledger |
| `docs.md` | `docs/**` | Section 22: Diátaxis, and tutorial code included from tested files, never pasted |
| `claude-kit.md` | `.claude/**`, `CLAUDE.md`, `REVIEW.md` | Every hook change comes with its test, and `policy.toml` stays in step with the rules |

**Subagents: five jobs a fresh context does better.** A subagent earns its place by doing what the main session can't do for itself: judge work it didn't write, work under narrower permissions, or keep long logs out of the conversation. Handing a task to another agent doesn't make the answer better, so the main session plans and writes the code, and five subagents check it. Each has one job, a description that routes only to it, the fewest tools that job needs and a model sized to it.

| Subagent | Its one job | Model | Tools | When it runs |
| --- | --- | --- | --- | --- |
| `test-writer` | Turns the plan's acceptance checks and public interfaces into failing tests before the code exists | Sonnet | Read, Grep, Glob, Bash; Edit and Write on test paths only | After the plan is approved, and again when a test must change |
| `code-reviewer` | Correctness: logic, edge cases, error handling, and whether each test would fail without the change | Opus | Read, Grep, Glob, read-only Bash | Every code change |
| `pattern-reviewer` | Fit with the blueprint: layers, ports, plugin rules, the patterns and bans in sections 2, 6 and 8, and nothing the task doesn't need | Opus | Read, Grep, Glob, read-only Bash | Every plan, every code change, and each phase as a whole |
| `security-reviewer` | Secrets, injection, unsafe subprocess and file handling, CI permissions, untrusted text reaching an agent, pentest scope rules | Opus | Read, Grep, Glob, read-only Bash | Only when the diff touches config, secrets, CI, AI, the QA pipeline, the console or the pentest plugin |
| `verifier` | Runs the gate recipes or reads a failed CI run, and returns a short summary instead of logs | Haiku | Read, Grep, Bash limited to `just` and `gh run view` | Before review, and on a red CI run |

- The three reviewers run in parallel. One reviewer tends to fixate on one kind of issue at a time, so each lens gets its own context, and the security lens runs only where it matters.
- Reviewers report correctness and rule violations and skip style. A reviewer asked for problems always finds some, and fixing every finding adds layers and tests for cases that can't happen, so blockers and majors are fixed and minors are logged.
- Each subagent returns one JSON record: a verdict, then findings with severity, the `REVIEW.md` rule or blueprint section, file, line, evidence and fix. A hook checks it against `record.schema.json` and sends a malformed record back.
- Subagents can't start subagents (`CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH=1`), so the main session is the only orchestrator and every hand-off shows in one transcript.
- Tool limits are enforced, not requested: the `tools` list leaves Edit and Write out for reviewers and the verifier, and the Bash guard reads each call's agent type and gives reviewers read-only commands only.

A subagent file holds a role, not a procedure:

```markdown
---
name: pattern-reviewer
description: Checks a plan or a diff against the blueprint's architecture rules (layers, ports, plugins, patterns, bans). Use after a plan is written and after every code change.
tools: Read, Grep, Glob, Bash
model: opus
effort: high
maxTurns: 30
---
You review and never edit. Read the task file, the blueprint sections it cites, then the
diff (git diff HEAD). Check sections 2, 6 and 8 rule by rule, and flag anything the task
doesn't need: a new abstraction, pattern or dependency the blueprint doesn't name.
Cite the section for every finding, apply REVIEW.md for severity, and skip style.
Return only the JSON record that .claude/schemas/record.schema.json describes.
```

**Workflow skills** hold the procedures, and the subagents only do their part in them. Skills that act for the maintainer set `disable-model-invocation: true`, so only a person starts them.

| Skill | What it does | Started by |
| --- | --- | --- |
| `implement-task <id>` | The task loop below, from loading the task to the commit; it injects the task file and `git status` when it starts | A person |
| `review` | Reads the changed paths, picks the reviewers `policy.toml` requires for them, and runs them in parallel | Claude or a person |
| `phase-gate <n>` | Runs the phase's exit gate from the roadmap, the full suite three times, core coverage, a mutation run on the core modules the phase changed, the removal matrix once it exists, and a whole-phase review; writes `docs/progress/gates/phase-<n>.md` | A person |
| `fix-ci` | Has the verifier read the failed run, reproduces the failure locally, and fixes it through the same loop | Claude or a person |
| `new-adr` | Turns a decision, or a disagreement with the blueprint, into a numbered MADR record linked from the section it changes | Claude or a person |
| `learn` | Turns a correction a person had to make twice into a line in the right rule file, or into a proposed check when it keeps coming back | A person |

The whole-phase review catches what per-task reviews miss: drift spread over many small changes, duplicated helpers, and abstractions no test needs. After this document changes, a person runs `just blueprint-sync` to refresh `docs/blueprint/`.

**Hooks: the checks that always run.** Hooks are Python scripts in `.claude/hooks/`, called in exec form (`command` plus `args`) so they behave the same on Windows. They read one policy file, `policy.toml`, which lists the guardrail paths, the reviewers each path needs and the banned patterns per path, and each has unit tests that feed it recorded event JSON. The guards set `onFailure: "block"`, so a guard that crashes stops the action instead of waving it through.

| Event (matcher) | Script | What it does | Outcome |
| --- | --- | --- | --- |
| `SessionStart` (startup, resume, clear, compact) | `session_context.py` | Adds the branch, the active task's goal, status and open findings, and the last log lines; after compaction it restores the task | Context |
| `UserPromptSubmit` | `prompt_guard.py` | Stops a prompt that contains a credential before it reaches Claude; records the task a person starts with `/implement-task <id>` and the plan approval they type as `approve <id>`, which only a person's prompt can produce | Blocks or records |
| `PreToolUse` (Bash) | `bash_guard.py` | Parses the command: no force push or push to `main`, no `--no-verify`, no `reset --hard` or broad `rm`, no `pip`, `curl` or `wget`, no reads of `.env` files or `secrets/`, no shell writes to guardrail or task files, including through code run by python, a shell or another interpreter, and no `git apply` or `patch`; quoted text and heredocs stay with the command that owns them, and a heredoc that is only data isn't read as commands; reviewers get read-only commands only | Denies |
| `PreToolUse` (Edit, Write) | `edit_guard.py` | Guardrail files and paths outside the task's allowed paths ask a person; section 8's bans in test code (sleeps, `wait_for_timeout`, XPath, skips without a ticket) are refused; the test-writer may write only test paths, and the main session can't edit the tests it wrote; nothing outside `docs/progress/` changes before a person approves the task's plan, though scratch files in the temp folder outside the repository are allowed for trying things out | Asks or denies |
| `PostToolUse` (Edit, Write on `*.py`) | `format_after_edit.py` | Runs `ruff format` and `ruff check --fix` on the file and hands what remains back to Claude | Feedback |
| `PreToolUse` (Bash, `if: Bash(git commit *)`) | `commit_gate.py` | Checks the definition of done, below | Denies |
| `PreToolUse` (SubagentHandback) and `SubagentStop` (the five subagents); `PostToolUse` after `just verify` | `record.py` | Checks the subagent's JSON against the schema, from the hand-back message of a background subagent or the last message of a foreground one, and stores it with the hash of the current diff; for the test-writer, keeps a snapshot of the test files it wrote (test modules and conftest, not helpers beside them). After `just verify`, it stores the script's own result for this diff, so no model can claim a green run | Denies or blocks until valid |
| `Stop` | `stop_gate.py` | Runs `just check-fast` on the changed files and a secrets scan of the diff; when the same failure repeats with no progress, it marks the task BLOCKED instead of looping. A task already marked blocked, a turn that ends while a subagent works in the background, and a plan waiting for a person's approval get only the secrets scan | Blocks |

**The commit gate is the definition of done.** A commit goes through only when all of this holds for the exact diff being committed:

- every change is staged: one task, one commit;
- a person approved the task's plan, and the plan hasn't changed since;
- a passing verify record exists for this diff: static checks, then the task's tests three times, in random order and in parallel;
- every reviewer the changed paths require has a passing record for this diff, with no blocker or major left open;
- no test lost an assertion, gained a skip or xfail without a ticket, or disappeared, compared with the last commit and with the test-writer's snapshot, and `just verify red` showed the test-writer's new tests failing before the code existed (a test that only gained assertions since still counts; one added or rewritten needs a red run of its own);
- the message is a conventional commit that names the task, `docs/progress/LOG.md` has the task's entry, and its row in `docs/progress/PLAN.md` agrees with the task file.

Then prek runs its usual git hooks (ruff, Gitleaks, the pygrep bans), and a person still merges: branch protection and CODEOWNERS have the last word, as principle 11 requires.

**The task loop**

> Diagram (task loop · 10 steps in 4 lanes): see the live doc at https://claude.ai/artifact/BxWDTBXro5TKWBvp4tM71v

Only the main session writes code. The subagents check it from a fresh context, the hooks decide whether a commit may happen, and a person approves the plan and merges.

1. `/implement-task P0-03` loads the task from `PLAN.md` and the blueprint sections it cites.
2. The main session writes the plan into the task file: steps, public interfaces, acceptance checks as commands, allowed paths, and the library versions it checked.
3. The pattern-reviewer checks the plan against the blueprint, and a person approves it or sends it back.
4. The test-writer writes failing tests from the acceptance checks, and the verifier confirms they fail for the right reason.
5. The main session writes code and docs until the tests pass; each edit is checked for scope and bans, then formatted.
6. The verifier runs `just verify` and returns a short summary.
7. The reviewers run in parallel. Blockers and majors go back to step 5 at most twice; after that the task is BLOCKED and waits for a person.
8. The commit gate checks every record against the diff, `LOG.md` gets one line, and the task file is marked done.
9. A person pushes, opens the pull request and merges after CI; `git push` and `gh pr create` always ask.

Every phase is broken into tasks up front. `PLAN.md` is the index, and each task has its own file in `docs/progress/tasks/` naming its blueprint sections, its acceptance checks as commands, and the paths it may change, small enough for one session. Tasks of later phases are drafts: the gate that closes each phase re-checks the next phase's task files against the code that now exists, so each plan uses what the phase before it taught.

**Permissions and the sandbox.** The shared settings carry the rules everyone gets. Deny and ask rules apply at once, while allow rules wait until each person trusts the folder. A hook's deny holds in every permission mode, bypass included, and an explicit ask rule is never auto-approved, which is why guardrail files sit in `ask` instead of relying on auto mode's classifier. The hooks from the table above are registered in the same file and left out here.

```json
{
  "$schema": "https://json.schemastore.org/claude-code-settings.json",
  "permissions": {
    "allow": ["Bash(just *)", "Bash(uv run *)", "Bash(uv sync *)", "Bash(git diff *)", "Bash(git log *)",
              "Bash(git add *)", "Bash(git switch *)", "Bash(gh run view *)",
              "WebFetch(domain:docs.pytest.org)", "WebFetch(domain:playwright.dev)",
              "WebFetch(domain:docs.astral.sh)", "WebFetch(domain:docs.pydantic.dev)"],
    "ask": ["Bash(git push *)", "Bash(gh pr create *)", "Bash(uv add *)", "Bash(uv remove *)",
            "Edit(/.claude/**)", "Edit(/CLAUDE.md)", "Edit(/AGENTS.md)", "Edit(/REVIEW.md)",
            "Edit(/justfile)", "Edit(/docs/blueprint/**)", "Edit(/.github/**)"],
    "deny": ["Read(./.env)", "Read(./.env.*)", "Read(./secrets/**)", "Bash(curl *)", "Bash(wget *)"]
  },
  "sandbox": {
    "enabled": true,
    "filesystem": {
      "allowWrite": ["~/.cache/uv", "~/Library/Caches/uv"],
      "denyWrite": [".claude", "CLAUDE.md", "AGENTS.md", "REVIEW.md", "justfile", "docs/blueprint"]
    },
    "network": { "allowedDomains": ["pypi.org", "files.pythonhosted.org", "github.com", "api.github.com"] }
  },
  "env": { "CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH": "1" },
  "autoMemoryEnabled": false,
  "enabledPlugins": { "pyright-lsp@claude-plugins-official": true }
}
```

- Shell commands write only inside the project and the uv cache, reach only the package index and GitHub, and can't write guardrail files at all; file edits to those files ask a person. Each phase adds what its tools need, such as the Playwright browser cache and the demo app's local port in phase 1.
- The sandbox needs macOS, Linux or WSL2. On native Windows commands run unsandboxed, so maintainers on Windows run Claude in WSL2 or the devcontainer; the hooks, ask rules and commit gate apply everywhere.
- Auto memory is off: lessons go into reviewed rule files through `/learn`, so every session and every reviewer reads the same rules from Git.
- The pyright plugin shows Claude type errors right after each edit in terminal sessions; `just setup` installs `pyright` as a uv tool so its language server is on the path.
- A shared settings file can't switch on auto mode, but interactive sessions start in it by default, and none of the guards depends on the mode.

**Unattended and parallel work**

- One task, once a person has approved its plan: `claude -p "/implement-task P1-04" --permission-mode auto --permission-prompts none --max-budget-usd <cap>`. Hooks still run (no `--bare`), so every gate holds; anything that would ask, such as `git push`, is refused, and the run ends with a local commit for a person to push.
- Several tasks: a shell loop starts one such run per approved task, each a fresh session, and stops at the first BLOCKED task.
- Parallel: independent tasks run in separate worktrees (`claude -w <task>`), each on its own branch with its own `.claude/state/`. Agent teams stay off: they are experimental, they turn the subagents Claude names into teammates, and each teammate is a full session. Phase 4's independent plugins are the one place worth a trial.

**What the builder costs.** It runs on the maintainer's Claude plan and adds no service. The Opus reviewers on every change are most of the extra spend, so the verifier runs on Haiku, the security reviewer runs only on sensitive paths, subagents can't start subagents, and each task starts from `/clear`. Unattended runs carry `--max-budget-usd`, and `/usage` shows the trend.

**Where each kind of blueprint rule is enforced while the template is built**

| Kind of rule | Examples from this blueprint | Enforced by |
| --- | --- | --- |
| Rules a tool can check | The sleep and raw-HTTP bans, pyright strict, import contracts, AST architecture tests, Semgrep locator rules, Gitleaks | The edit guard and format hook as Claude writes, `just check-fast` at each stop, the verify record at commit, and CI |
| Rules about the test system | Any order and in parallel, three green runs, 90% core coverage, mutation testing | The verifier (random order, xdist, three runs) and the phase gate (coverage, mutmut on the core modules a phase changed) |
| Design rules that need judgment | Arrange by API, page objects never assert, one home per pattern, delete-to-remove, pay only for what you use, nothing the task doesn't need | The pattern-reviewer, citing the section, and the code-reviewer for the tests |
| Security and AI guardrails | No secrets in code or logs, untrusted text as data, AI never decides pass or fail, the pentest scope, no write tokens in agent jobs | The security-reviewer; for Claude itself, the sandbox, the deny rules and the prompt guard |
| Process rules | Conventional commits, an ADR per decision, docs built from tested code, the seven-day cooldown, nothing merged without a person | The commit gate, `new-adr`, the reviewers, the ask rules on `uv add` and `git push`, and CODEOWNERS |

**What goes wrong when an AI builds a project, and what catches it**

| Failure | What catches it |
| --- | --- |
| An API recalled from memory that doesn't exist or has changed | The plan names the versions it checked; pyright's language server flags the call on the next edit; the tests fail |
| Tests written to fit the code, or tests that can't fail | Tests come first, from the acceptance checks, by the test-writer; the code-reviewer asks whether each would fail without the change; the phase gate's mutation run |
| Getting to green by weakening a test, a lint rule or a gate | The commit gate's assertion check; guardrail files ask a person; `--no-verify` is refused |
| "Done" claimed without running anything | The commit gate reads records tied to the diff, never the summary |
| Scope creep and extra abstraction | The task's allowed paths; the pattern-reviewer flags what the task doesn't need; minors are logged, not fixed |
| Drift from the blueprint across many tasks | Path rules load the right sections; the whole-phase review; disagreements become ADRs |
| Context lost in a long session | One task per session; state in the task file and the log, restored after compaction |
| Instructions hidden in a fetched page | Fetches only from allowed domains, `curl` and `wget` denied, the network limited by the sandbox |
| A fix loop that never ends | Two review rounds at most, and a Stop hook that marks the task BLOCKED instead of looping |
| The agent editing its own guardrails | Shell writes denied by the sandbox, file edits that ask a person, and CODEOWNERS at merge |

**Considered and left out**

- A planner subagent: the main session plans in the task file, and the pattern-reviewer and a person check the plan. Passing the same task to another agent doesn't improve it.
- An implementer subagent: splitting the writing across agents loses context and adds hand-offs.
- Docs and CI-fixing subagents: the writer updates docs in the same task, where the reviewers see them, and the verifier reads CI logs.
- Prompt or agent hooks as gates: they would put a model's judgment in the pass path. Gates stay scripts; judgment stays with the reviewers.
- Auto memory and subagent memory: notes the agent keeps for itself, which no reviewer approves; `/learn` puts lessons into reviewed rule files instead.
- Agent teams by default: experimental, costly, and they change how named subagents launch.
- MCP servers for the builder: Git, `gh` and WebFetch cover phase 0.0, and the product's own MCP setup arrives in phase 5.

**Builder kit and product kit.** The builder kit is Claude-native on purpose: it is the maintainers' tool, it relies on features only Claude Code has, such as hooks and permission rules, and Copier keeps all of it out of generated projects. The product kit from phase 5 stays agent-neutral (`AGENTS.md` and `.agents/`, rendered by `just ai-sync`), and `ai-sync` writes only the files it generated, so both kits share `.claude/` without touching each other. The builder uses the product kit as it lands: the test-writer preloads `write-ui-test` and `write-api-test`, the code-reviewer preloads `review-test-code`, and the commit gate's assertion check moves into `ai-agents` as the agent-job verification, which the hook then calls, so each check exists once.

**Gate.** Phase 0.0 is done when all of this can be shown:

- `just hooks-test` is green: every hook has an allow case and a refuse case, including the seeded bad changes (a deleted assertion, a `time.sleep` in a test, an edit to `.claude/settings.json`, `git commit --no-verify`, a read of `.env`, a force push and an unreviewed commit).
- The `claude-config` workflow is green: the settings validate against their schema, subagent and skill front matter is valid, `CLAUDE.md` stays under 200 lines, and descriptions stay within their limits.
- A dry-run task on a scratch branch passes every step from plan to commit, with all its records; a seeded weakened test is then refused, and the branch is deleted.
- `/hooks`, `/agents` and `/status` show the project's hooks, subagents and settings, and `claude doctor` reports no rejected entries.
