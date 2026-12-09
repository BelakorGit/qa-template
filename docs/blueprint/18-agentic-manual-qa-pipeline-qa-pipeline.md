## 18. Agentic manual QA pipeline (`qa_pipeline/`)

`qa_pipeline/` turns a user story into reviewed test cases, executed sessions, filed bugs, automation pull requests and a test summary report. One agent per ISTQB test activity does the work, and a human gate sits wherever a wrong call would be costly.

> Diagram (QA pipeline · 10 stages, 6 human gates, 2 loops): see the live doc at https://claude.ai/artifact/BxWDTBXro5TKWBvp4tM71v

Both loops are the normal path, not failures: review sends weak cases back to design, and fixed bugs return to execution. Every stage writes files people can review before the next gate.

| # | Stage | ISTQB activity | Agent | Produces | Gate |
| --- | --- | --- | --- | --- | --- |
| 0 | Intake | Test basis | `collector` | `basis.md`, `requirements.yaml` from tracker, docs and designs via MCP | – |
| 1 | Analyze | Test analysis | `analyst` | Test conditions, ambiguities and questions, `risks.yaml` (likelihood × impact) | G1: product owner answers the questions |
| 2 | Plan | Test planning | `strategist` | `test-plan.md`: scope, approach per risk level, test types, environments, data, entry and exit criteria | G2: QA lead approves |
| 3 | Design | Test design | `designer` + deterministic tools | `cases/*.md`, `charters/*.md`, coverage map | – |
| 4 | Review | Static testing of testware | `critic` (rubric) + a person | `review.md` with scores and fixes | G3: PR approval |
| 5 | Implement | Test implementation | `preparer` | A `kind: manual` run profile for the story's manual cases, the data recipes they need, environment readiness and a risk-ordered run plan, in one pull request | – |
| 6 | Execute | Test execution | People in the console's Manual runs; `explorer` for agent sessions | Allure results labelled `manual`; `sessions/*.md` | – |
| 7 | Defects | Execution: defect reporting | `bug_draft` (section 17) | Bug drafts in the console's review queue, matched by signature and filed through `qakit.defects` | G4: a person confirms before filing |
| 8 | Automate | Hand-off to automation | `automation-selector` + `test-generator` | `automation-backlog.yaml`, a test PR linked by `tms` ID | G5: code review |
| 9 | Complete | Test completion, monitoring and control | `reporter` | `summary-report.md`, `traceability.csv`, metrics, lessons learned | G6: people make the release decision |

**Two profiles.** `lite`, the default, runs analyze, design, review and automate (stages 1, 3, 4 and 8) with gates G1, G3 and G5. Intake is a plain tracker read, automate runs as `generate_test` agent jobs (section 17), and execution and bug filing go through run profiles and the QA Console. `full` runs all ten stages for high-risk or regulated work; both use the same gateway, budget and agent runner.

```text
qa_pipeline/
├── AGENTS.md                  # rules for any agent working here
├── pyproject.toml             # a uv workspace member that adds the qakit qa commands
├── pipeline.yaml              # profiles (lite, full), stages, agents, gates, token caps
├── agents/<agent>/            # SKILL.md (prompt + front matter), examples/, rubric.md
├── schemas/                   # pydantic models -> JSON Schema: Requirement, Risk, TestCondition,
│                              #   TestCase, Charter, RunResult, Defect, SummaryReport
├── knowledge/                 # technique guides, heuristics, severity matrix, defect taxonomy, glossary
├── tools/                     # deterministic helpers: boundaries, decision tables, state models,
│                              #   pairwise (allpairspy), risk scoring, duplicate search
├── runner/                    # `qakit qa` commands: Pydantic AI agents, MCP toolsets, state machine, gates, costs
├── evals/                     # golden stories -> expected conditions and cases; scorers
└── workspace/<release>/<STORY-KEY>/     # generated artifacts, committed and reviewed in PRs
    ├── basis.md  analysis.md  risks.yaml  test-plan.md
    ├── cases/  charters/  review.md
    ├── sessions/                  # exploratory notes; results live in Allure, bugs in the tracker
    ├── automation-backlog.yaml
    └── summary-report.md  traceability.csv  state.json
```

**Test cases are code.** Markdown with YAML front matter, validated against `schemas/` in CI and linked to automated tests in both directions.

```markdown
---
id: TC-SHOP-142-03
title: Guest checkout rejects an expired card
requirements: [SHOP-142]
risk: high
technique: equivalence-partitioning
priority: P1
preconditions: ["Product with stock >= 1", "Guest session"]
data: {card: expired-visa}
automation: automated        # candidate | automated | manual-only
automated_by: tests/ui/e2e/shop/checkout/test_guest_checkout.py::test_expired_card_is_rejected
---
| # | Step | Expected result |
|---|------|-----------------|
| 1 | Add the product to the cart and open checkout | Checkout offers a guest option |
| 2 | Pay with an expired card | "Card expired" is shown and no order is created |
```

**Test design is technique-driven, and the arithmetic is not done by the model**

| Condition type | Technique | Helper |
| --- | --- | --- |
| Inputs and ranges | Equivalence partitioning, boundary value analysis (2- and 3-value) | `tools/boundaries.py` |
| Business rules | Decision tables, cause-effect | `tools/decision_table.py` |
| Workflows and statuses | State transition (0- and 1-switch coverage) | `tools/state_model.py` |
| Configurations | Pairwise and n-wise | `tools/pairwise.py` (allpairspy) |
| Journeys | Use-case and scenario testing | – |
| Experience | Error guessing, heuristic checklists, exploratory charters | `knowledge/heuristics/` |

**The runner**

- `qakit qa run SHOP-142 --profile lite`, `qakit qa run SHOP-142 --until design`, `qakit qa status`, `qakit qa approve SHOP-142 G2`, `qakit qa resume`; `just qa SHOP-142` is the short form.
- Each stage is a typed function: a Pydantic AI agent whose `output_type` is the stage schema, so output is validated, and retried when invalid, before anything is written.
- Tools are MCP toolsets (tracker, docs, designs, Playwright MCP for the explorer) plus the deterministic helpers. Traceability and counting never go to a model.
- State lives in files plus `state.json`: resumable, diffable and reviewable in pull requests. Durable execution (Temporal or DBOS through Pydantic AI) is added only for sessions that run for hours.
- A stage waits in `awaiting_approval` until a person runs `qakit qa approve` or merges the PR; the approval records who and when.
- `pipeline.yaml` defines the two profiles and each stage's token cap; the model and the budget share come from `config/ai.yaml`; a redacted audit log keeps every prompt and output.
- Same prompts, two runtimes: `agents/<name>/SKILL.md` follows the Agent Skills format, so `just ai-sync` publishes them as `qa-*` skills and a QA engineer can run any stage interactively from any agent in the section 17 matrix.

**Exploratory sessions run inside a fence**

- Test environments only, with a domain allowlist and dedicated test accounts.
- Every session has a charter, a time box and a step budget; destructive actions only when the charter allows them.
- Everything is recorded: trace, screenshots, console and network errors, and session notes covering what was explored, bugs, questions and new risks.

**Traceability, TMS and quality of the agents**

- The chain is requirement → condition → case → automated test (Allure `tms` link) → run result → defect; `traceability.csv` is built from files and Allure results without a model.
- Git is the source of truth. TMS plugins (Xray, Zephyr, TestRail, Azure Test Plans, Qase, Allure TestOps; section 19) mirror cases and results for teams that want a TMS screen.
- `evals/` holds golden stories with expected conditions, risks and cases, re-run on every prompt or model change. Tracked metrics: condition recall against the golden set, duplicate-case rate, critic score, how much reviewers edit, bug acceptance rate and cost per story.
