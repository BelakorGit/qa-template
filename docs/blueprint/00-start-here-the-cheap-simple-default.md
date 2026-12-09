## 0. Start here: the cheap, simple default

The default install needs no paid tool, cloud account or AI key: its only running cost is CI minutes beyond your plan's free allowance, and it is built to reach a green smoke run within 30 minutes. Every other part of this blueprint is a module a team switches on when it needs it, with its monthly cost listed first.

**What the default install contains**

| Part | Default | Why |
| --- | --- | --- |
| Kernel, SUT layer, pytest, Playwright on Chromium, Allure Report 3 | On | What every test needs |
| ruff, pyright, import-linter, prek, `just`, devcontainer | On | Best practices enforced from the first commit, at no cost |
| `AGENTS.md`, skills and `just ai-sync` for the agents you use | On | Any coding agent works on day one, and the template itself spends nothing on AI |
| One CI plugin with the PR, main, nightly and housekeeping lanes | On | Four lanes cover most teams (section 16) |
| Accessibility checks with axe-core on key pages | On | Free and fast |
| Cloud, tracker, test management, QA Console, AI, AI pentest, performance, contract, visual, mobile | Off | Each is one Copier answer away |

**Setup in six steps**

1. Install Git and uv, then add just with `uv tool install rust-just`, or open the repository in its devcontainer, which already has all three.
2. Run `uvx copier copy gh:<your-org>/qa-template my-qa` and answer the questions below; every default is the cheapest choice.
3. Run `cd my-qa && just setup`: it syncs the workspace, installs Chromium, installs the pre-commit hooks and creates `.env` from `.env.example`.
4. Put the app's base URL and one test account in `.env`, then run `just doctor`.
5. Run `just test ui -m smoke`, then `just report` to open the Allure report.
6. Push the repository: the CI plugin you picked runs the PR lane.

**Windows and company networks.** The template runs on Windows, macOS and Linux. Recipes call `uv run qakit …` instead of shell scripts, the justfile sets `windows-shell` to PowerShell, `.gitattributes` fixes line endings, and the template repository runs `just check` on Windows every week. Behind a company proxy that inspects TLS, `just doctor` spots certificate errors and prints the fix: `UV_SYSTEM_CERTS=true` for uv, `NODE_EXTRA_CA_CERTS` for Playwright's browser download and the npm-based agent tools, and `PLAYWRIGHT_DOWNLOAD_HOST` for an internal mirror. The devcontainer and the CI image already contain the browsers.

**The Copier questions** (the first choice is the default)

| Question | Choices |
| --- | --- |
| App name and URLs | Your values |
| Test types | UI, API and accessibility; add contract, performance, security scan, visual or mobile |
| Cloud | None, Azure, AWS or GCP |
| CI | GitHub Actions, Azure DevOps, GitLab or Bitbucket |
| Bug tracker | None, Jira or Azure Boards |
| Test management | None (Git and Allure), Xray, TestRail or Azure Test Plans |
| AI | Off, triage only, or everything; a monthly limit, $50 by default |
| QA Console | No or yes |
| AI pentest | No or yes |

To add a module later, run `copier update` and change that answer; to drop one, delete its folder (section 5).

**Add it when you need it** (monthly cost for the Team in section 24)

| Module | Add it when | Monthly cost |
| --- | --- | --- |
| Cloud plugin | Tests must read or write cloud resources | $0; your cloud bills its own usage |
| Bug tracker | Bugs should be filed straight from failures | $0 with a tracker you already have |
| QA Console | Manual testers should run suites, step through manual cases, create test data and file bugs without a terminal | About $30 hosted, $0 on an existing VM |
| AI triage, healing and bug drafts | Failures arrive faster than people can read them | About $8 |
| QA pipeline, lite profile | Stories need test cases faster than people can write them | About $10 |
| Headless agent jobs | Locator and page-object churn costs hours every week | About $38 |
| AI pentest | You have a staging environment and a written authorization | About $70 monthly plus pre-release; $187 weekly |
| Test management tool | The organization already pays for one, or auditors ask for its reports | $0 to $228 |
| Performance, contract, visual, mobile | The product has SLOs, several services, a stable UI or native apps | $0 in licences |

**How it stays cheap to run**

- Business rules are tested through the API; the UI suite covers critical journeys only, which keeps CI minutes low.
- The PR lane runs smoke tests on Chromium; cross-browser runs and scans wait for the nightly lane.
- AI stays off until you set a monthly limit, and the limit holds (section 17). Haiku answers first, and Sonnet runs only when Haiku is unsure.
- A self-hosted runner removes most CI cost once minutes grow.

**Find your part**

| You are | You work in | Every day you | Start with |
| --- | --- | --- | --- |
| Manual tester | The QA Console, in a browser | Start run profiles, step through manual cases, create test data from recipes, review failures, file bugs | Section 20 and the console tutorial |
| Automation QA | Your IDE and `just` | Scaffold and record pages, write flows and tests, debug and reproduce failures, review agent pull requests | Sections 8, 9, 10 and 14 |
| QA lead | Allure reports, the console's history, the QA pipeline | Approve run profiles and data recipes, watch flaky rates and gates, sign off releases | Sections 15, 16 and 18 |
| Developer | The pull request | Read the test comment, rerun a failure locally with its reproduce command, keep the `data-testid` contract | Sections 15 and 16 |
| Security reviewer | The console's review queue | Confirm or dismiss AI pentest findings | Section 12 |
| Template maintainer | Claude Code, in the template repository | Start tasks with /implement-task, approve plans, review changes to guardrail files, merge each task's pull request | Section 23, Phase 0.0 |
