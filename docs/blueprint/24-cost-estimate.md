## 24. Cost estimate

Most of the template is free and open source. Money goes to AI tokens and seats, CI minutes beyond free allowances, test management seats and hosting for the QA Console. Prices are list prices in USD without tax, checked on 26 Nov 2026. Token volumes are planning assumptions, so read the totals as an order of magnitude and replace them with measured usage after the first month.

**Free.** Python, pytest, Playwright, Allure Report 3, Locust, ZAP, axe-core, Schemathesis, Pact with a self-hosted broker, testcontainers, Toxiproxy, Mailpit, Renovate, Copier, just, the QA Console's whole stack and the open-source pentest engines (Strix, Shannon Lite, PentAGI), which cost only the model tokens they use. Free tiers cover a small team: Jira up to 10 users, Qase up to 4 seats, Azure DevOps with 5 users and one hosted job of 1,800 minutes a month, GitHub Free with $12 of Actions compute, GitLab Free with 400 compute minutes, Bitbucket Free with 50 build minutes. GitHub does not charge for self-hosted runners today.

**Paid building blocks**

| Item | List price | Note |
| --- | --- | --- |
| Claude API: Sonnet 5.5 | $2 input, $10 output per million tokens | Default for healing and the QA pipeline, and for triage when Haiku is unsure; cache reads $0.10 |
| Claude API: Haiku 5.5 | $0.10 input, $0.50 output per million tokens (prompts up to 100k) | First pass for triage, bug drafts and classification |
| Claude API: Opus 5.5 | $4 input, $20 output per million tokens | Exactly twice Sonnet; keep it for the hardest pipeline stages. The Batch API halves any model's price |
| Claude plans with Claude Code | Pro $20 a month ($17 on annual billing), Max $100, Ultra $200; Team seats $20 standard or $100 premium (annual) | Pro or Team Standard covers most automation QAs; premium seats only when usage limits bite |
| GitHub Copilot (alternative) | Pro $10, Pro+ $39; Business $19 and Enterprise $39 per user a month | Moving to usage-based AI credits |
| GitHub Actions | Linux $0.006, Windows $0.010, macOS $0.062 per minute; monthly allowance $12 (Free), $18 (Pro, Team), $300 (Enterprise Cloud) | Standard runners are free for public repositories |
| Azure Pipelines | $40 a month per extra Microsoft-hosted parallel job, $15 per extra self-hosted job; Basic users free up to 5, then $6 | Basic + Test Plans: $52 per user a month |
| GitLab | Premium $29 per user a month with 10,000 compute minutes; extra minutes $10 per 1,000 | Ultimate by quote, 50,000 minutes |
| Bitbucket | Standard $3.65 per user a month with 2,500 build minutes; Premium $7.25 with 3,500; extra minutes $10 per 1,000 | Price per user for 6 to 100 users |
| Jira Cloud | Free up to 10 users; Standard $9.70, Premium $19.60 per user a month (1 to 100 users, since 13 Oct 2026) | Usually already paid for |
| Xray or Zephyr (Jira apps) | $10 a month flat up to 10 Jira users, then priced on the whole Jira site's user count | Cheap on a small site, expensive for a small QA team inside a large Jira |
| TestRail | Essentials $22 (up to 5 users), Professional $38, Enterprise $78 per user a month, billed annually |  |
| Qase, Testmo, Allure TestOps | Qase Teams $35 per user a month (annual); Testmo Team $59 for 5 users, $99 for 10; Allure TestOps Cloud $39 per user a month |  |
| Commercial AI pentest | XBOW Pentest On-Demand from about $4,000 to $6,000 per test at launch; Burp Suite Professional $499 per user a year with metered Burp AI credits | Optional |
| Cloud browsers and load (optional) | BrowserStack Automate $99 per parallel test a month (annual); Azure Load Testing $0.15 per virtual-user hour up to 10,000; Playwright Workspaces per test minute after a 100-minute trial | A 30-minute run with 500 users is 250 virtual-user hours, or $37.50 |
| Docker Desktop | Free for small businesses; $9 to $24 per user a month above 250 employees or $10M revenue | Docker Engine or Podman on Linux avoid it |

**AI cost per task** (token counts are assumptions)

| Task | Model | Tokens in / out | No caching | Default: caching and Batch API |
| --- | --- | --- | --- | --- |
| Failure triage note | Haiku 5.5 first; Sonnet 5.5 when Haiku is unsure | 12,000 / 800 | $0.0016 on Haiku, $0.032 on Sonnet | $0.007 live; $0.003 on average, with repeats free and nightly calls batched |
| Locator heal: one call plus a deterministic patch | Sonnet 5.5 | 25,000 / 1,500 | $0.065 | $0.051 |
| Bug draft in the QA Console | Haiku 5.5 | 8,000 / 1,000 | $0.0013 | $0.0012 |
| QA pipeline story, lite profile | Sonnet 5.5 | 376,000 / 28,000 | $1.03 | $0.52 |
| QA pipeline story, full profile (ten stages) | Sonnet 5.5 | 940,000 / 70,000 | $2.58 | $1.30 |
| Agent job: update a page object | Sonnet 5.5 through the Claude Agent SDK | about 600,000 / 25,000 over 15 turns | – | $0.45 |
| Agent job: generate a test from an approved case | Sonnet 5.5 through the Claude Agent SDK | about 1,500,000 / 60,000 over 30 turns | – | $1.11 |
| AI pentest run | The engine's model, capped by `llm_budget_usd` | varies | about $35 (planning figure from Shannon's own estimate, rescaled to Sonnet 5.5 prices) | The same: the engine makes its own calls |

The default column assumes a stable prefix of 60% of the input with a 90% cache hit rate, half of nightly triage and pipeline work sent through the Batch API, 35% of triaged failures repeating a known fingerprint, and Sonnet stepping in on 30% of triage calls. Agent jobs read about 90% of their input from the cache. Opus doubles every Sonnet figure.

**Monthly estimate for three team sizes, with the modules each typically switches on**

| Line item | Solo | Team: 6 QA, 2 of them automation | Org: 20 QA, 6 of them automation |
| --- | --- | --- | --- |
| Assumed volume | 150 triaged failures, 4 stories, 8 agent jobs, 1 pentest run | 1,000 failures, 20 stories, 40 agent jobs, a monthly and a pre-release pentest | 4,000 failures, 80 stories, 160 agent jobs, the same pentest cadence on 3 apps |
| AI at run time: triage, healing, bug drafts | $1 | $8 | $31 |
| QA pipeline agents (lite profile) | $2 | $10 | $41 |
| Headless agent jobs | $8 | $38 | $151 |
| AI pentest tokens | $35 | $70 | $210 |
| Coding-agent seats (Pro or Team Standard) | $20 | $40 (2 seats) | $120 (6 seats) |
| CI beyond free allowance (GitHub) | $0 (3,000 min on Pro) | $102 (20,000 min on Team) | $180 (80,000 min on Enterprise Cloud) |
| Test management | $0 (Git and Allure) | $0 (Git and Allure) | $0 (Git and Allure) |
| QA Console hosting (estimate) | $0 (runs locally) | about $30 | about $100 |
| **Total per month** | **about $66** | **about $300** | **about $830** |
| Per QA engineer | about $66 | about $50 | about $42 |
| AI share of the total | 100% | 56% | 66% |

The default install alone, with AI off and no optional module, costs $0 beyond CI minutes past your plan's allowance. Set `budget.monthly_usd` about 25% above the expected API spend: about $100, $200 and $550 for the three sizes. Seats, CI, test management and hosting are fixed prices and sit outside that limit.

**Heavier choices and what they add for the Team**

| Choice | Per month | Worth it when |
| --- | --- | --- |
| Weekly pentest instead of monthly | +$117 | The app is high-risk or changes fast |
| TestRail Professional for 6 testers | +$228 | The organization already standardizes on it |
| Premium seats for the 2 automation QAs | +$160 | Standard seats keep hitting their usage limits |
| Full QA pipeline instead of lite | +$16 | Stories are regulated or high-risk |
| Sonnet for every triage call | +$6 | Haiku scores too low in your triage evals |
| Self-hosted CI runner | −$102 | A spare machine or cluster is available |
| QA Console on an existing VM | −$30 | Any always-on host is available |

With every heavier choice the Team pays about $825 a month, so the lean defaults save about 64%.

CI cost depends on the vendor you keep. For the Team volume of about 20,000 Linux minutes a month: GitHub about $102, Azure DevOps $120 (three extra hosted jobs), GitLab about $100 (beyond Premium's 10,000 minutes), Bitbucket about $180, assuming the Git hosting plan is already paid. Self-hosted runners remove most of it. Hosting figures are estimates for one small container and a small managed PostgreSQL; price them in your cloud's calculator, or run the console on an existing VM or cluster for no extra licence cost.

**What moves the number**

- Pentest tokens are the largest AI cost at every size; the monthly cadence keeps the Team at $70 instead of $187.
- Caching, the Batch API, Haiku-first triage and the lite QA pipeline cut the rest of the Team's API bill from about $128 to $56 a month.
- Setting `effort` on every call keeps output tokens close to these estimates; a Sonnet 5.5 call left unset runs at `high`, with adaptive thinking.
- Headless agent jobs cost $0.45 to $1.11 each; each job's `max_usd` and the daily auto-merge cap bound them.
- A team already on Azure DevOps can use Azure Boards and Azure Test Plans ($52 per tester a month) instead of a separate TMS.
- One commercial AI pentest (from about $4,000) costs about as much as five years of the Team's monthly open-source runs.
- On GitHub, arm64 runners cost $0.005 a minute against $0.006 for x64, about $20 a month less for the Team, if your image and browsers run on arm64; keep visual baselines on one architecture. The 1-vCPU `ubuntu-slim` runner costs $0.002 for jobs under 15 minutes that need no `container:` or `services:`, such as workflow lint and notifications. GitHub postponed the $0.002-a-minute fee it announced for self-hosted runners, so those minutes carry no GitHub charge today.
- The cheapest workable setup is the default install on a self-hosted runner, with Jira Free if bugs should be filed: $0 in licences, paying only for your own compute.
