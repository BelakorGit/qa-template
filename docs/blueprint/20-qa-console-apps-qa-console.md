## 20. QA Console (`apps/qa-console`)

The QA Console is a small web app that lets manual testers run automation without a terminal. Automation QAs publish run profiles; a manual tester picks one, watches every step live, reviews each failure with its trace, and files a valid bug in the right project with one confirmed click. It is optional: delete `apps/qa-console/` and `plugins/console-reporter/` and everything else keeps working.

| Role | Can |
| --- | --- |
| Viewer | See runs, reports and history |
| Tester (manual QA) | Start run profiles and manual runs, create test data from recipes, run a failed test again once, review failures, file bugs, add notes |
| Author (automation QA) | All of the above, plus re-run in debug mode, quarantine tests and approve profile changes through Git review |
| Admin | Tracker and TMS connections, retention, role mapping |

Roles come from the sign-in provider's groups. The screens are: **Profiles** (catalog with owner, choices and last result), **Run** (live step tree, logs and screenshots per test; the Playwright trace viewer opens on any failure; the Allure report link appears when the run ends), **Review queue** (failures waiting for a decision, grouped by cause, with the AI triage note, similar past failures and known issues), **Manual runs** (test cases a person executes step by step), **Test data** (data recipes), **History** (pass rate, flaky tests and duration per profile) and **Audit log**.

**Run profiles.** A profile is a YAML file written by automation QA, validated against a pydantic schema in CI and merged only after review. The console lists profiles from the default branch only, and a tester can choose only among the values the profile exposes, so the console never runs arbitrary commands or pytest arguments.

```yaml
# config/run-profiles/checkout-smoke.yaml
name: Checkout smoke
owner: checkout-automation
description: Guest and signed-in checkout with card and PayPal, about 6 minutes.
select:
  markers: "smoke and checkout"
  paths: [tests/ui/e2e/checkout, tests/api/rest/orders]
parameters:                      # the only choices a tester gets
  env: { choices: [dev, staging], default: staging }
  browser: { choices: [chromium, firefox, webkit], default: chromium }
  locale: { choices: [en-US, de-DE], default: en-US }
runner: worker                   # worker: console-hosted | ci: started through CiTrigger
evidence: { trace: on, video: on, screenshots: on }
reruns: 0                        # every failure is shown, never retried away
timeout: 20m
review: required                 # the run closes only when each failure has a decision
```

**How the live view works**

1. The console queues the run in PostgreSQL. A worker container, built from the same image as CI, or the CI vendor through `CiTrigger`, starts pytest with the profile's selection and the tester's choices.
2. `plugins/console-reporter` registers an extra Allure listener, so each test start, step, attachment and result is posted to the console API in small batches as it happens. Allure result files are written as usual.
3. The API stores each event and sends a PostgreSQL `NOTIFY`; every open browser tab holds one server-sent events stream, and HTMX swaps in the updated step tree.
4. Traces of failed tests go to blob storage. The console serves Playwright's trace viewer and opens it with `?trace=` and a short-lived link. When the run ends, its results become an Allure 3 report and the console links each test to its page.
5. When the run ends, the tester who started it gets a browser notification, plus a Slack or Teams message when a notifier plugin is installed.

**Review and Create bug.** For each failure the reviewer picks one outcome. The AI triage note pre-selects one; the person decides.

| Outcome | What the console does |
| --- | --- |
| Product bug | Opens the Create bug flow below |
| Test defect | Creates a task for automation QA and offers to quarantine the test |
| Environment issue | Marks the result as infrastructure and notifies the environment's owners |
| Known issue | Links the open issue, adds an occurrence comment and records the known-issue entry |

**A review queue that scales**

- Failures are grouped by failure signature (section 15), largest group first, so one outage that fails 30 tests is one row. One decision, comment and bug link apply to the whole group.
- Each failure opens in plain words first: the test's docstring, the failing step in business language, the screenshot and the video. The AI note starts with two plain sentences, then the technical detail; the trace viewer is one click away.
- **Run again** re-runs one failed test once with the same choices. Its result sits beside the original, so a flaky failure shows before anyone files a bug, and the original failure stays on record.
- With `screenshots: steps` in a profile, every business step carries its own screenshot: a filmstrip a tester can read without the trace viewer.
- Keyboard shortcuts cover the queue: `j` and `k` move between failures, `1` to `4` pick the outcome and Enter confirms.

> Diagram (Create bug flow · 8 steps, 1 human confirmation): see the live doc at https://claude.ai/artifact/BxWDTBXro5TKWBvp4tM71v

The product-bug path from start to finish. The tracker sees nothing until the reviewer confirms, and the sign-in step appears only in per-user mode, for a reviewer without a valid token.

1. Draft: the routing rules (section 19) pick tracker, project and issue type; the bug-draft assistant (section 17) writes title, steps to reproduce, expected and actual result; the console adds environment, build, commit and links to the run, the Allure page and the trace.
2. Duplicate check: `qakit.defects` searches open issues by the failure's signature. If one matches, the dialog offers to add an occurrence to that issue instead.
3. Confirmation dialog: project, issue type, the tracker's required fields rendered from its create metadata, priority, and a checklist of evidence to attach (screenshot, video, trace, HAR, logs) shown after secret masking. Nothing is sent until the reviewer presses Confirm.
4. Sign-in, only in per-user mode: by default a service account files the issue, and its description names the reviewer and links back to the console. With `issue_tracker.auth: per_user`, a reviewer without a valid token signs in once through Jira OAuth or Microsoft Entra ID; tokens are stored encrypted and refreshed, and the reporter is the real person.
5. Create once: `qakit.defects` writes an outbox row keyed by run and signature, creates the issue, uploads the attachments and shows the new key. A double click or a timeout cannot create a second issue, because a retry first looks for the issue by its signature.
6. Link back: the key goes to Allure, to the TMS result and to the audit log (section 19).

**Manual runs**

Cases marked `manual-only`, or not automated yet, need a place to run even without a test management tool. A run profile with `kind: manual` selects Git test case files by path and front matter, for example every P1 case of story SHOP-142.

- The tester steps through each case in the console: steps and expected results come from the case file, and each step is marked passed, failed or blocked, with a note or a screenshot.
- A failed step opens the same Create bug flow, with the case's steps already filled in as steps to reproduce.
- Results are written as Allure result files labelled `manual`, so one Allure report shows manual and automated results side by side. With a test management plugin installed, they also go there through the `TestManagement` port.
- Cases stay in Git: the console never edits them, and a change to a case goes through a pull request.
- The QA pipeline's `preparer` writes these profiles for a story's manual cases, so the cases appear here as soon as their pull request merges (section 18).

**Test data on a button: data recipes**

Setting up test data by hand is often the slowest part of manual testing. A data recipe is a reviewed YAML file in `config/data-recipes/` that names a function in the SUT layer, the choices a tester may make and how long the data lives. The tester picks a recipe on the **Test data** screen, presses Create and gets back what was made.

```yaml
# config/data-recipes/order-shipped.yaml
name: Customer with a shipped order
owner: checkout-automation
description: For return and refund checks.
runs: sut.shop.flows.data:order_in_state    # a reviewed function built on factories and service objects
parameters:
  state: { choices: [PAID, SHIPPED, DELIVERED], default: SHIPPED }
  items: { choices: [1, 3], default: 1 }
environments: [dev, staging]                # never prod
keep_for: 24h                               # then the janitor deletes it
shows: [customer_email, order_number, order_url]
```

- The worker runs the recipe with the same image and settings as the tests, so a recipe is test code a person can call. If it creates an account, the console shows the password once, with a copy button.
- Everything it creates carries the `qa-manual-` prefix, and the janitor (section 13) deletes it once `keep_for` has passed, or at once when the tester presses Done.
- Recipes are reviewed like run profiles, and `just data <recipe>` runs the same recipe from a terminal.

**Architecture**

- API: FastAPI with its OpenAPI schema; SQLAlchemy 2.1 and Alembic on PostgreSQL. SQLite is enough for a local demo.
- Jobs: procrastinate, a PostgreSQL-backed queue, runs test runs, report builds and the tracker outbox.
- Live updates: PostgreSQL `LISTEN`/`NOTIFY` feeding server-sent events, so there is no Redis or message broker.
- Web: server-rendered Jinja2 templates with HTMX; the live step tree is an HTMX swap fed by those server-sent events, so there is no Node build. The JSON API keeps its OpenAPI schema for scripts and any later front end.
- Integrations go through the same kernel ports and plugins the tests use: `IssueTracker`, `TestManagement`, `CiTrigger`, `BlobStore`, `ReportHost` and `LlmClient`, with bugs filed through `qakit.defects`. The console holds no vendor code of its own.
- An optional `/mcp` endpoint serves the `qakit mcp` tools over Streamable HTTP behind the console's sign-in, for cloud agents (section 17).

**Security**

- Sign-in through OIDC (Entra ID, Okta, Google or Keycloak) or with GitHub or GitLab accounts, through Authlib, so a small team without a company identity provider can still host the console; roles from groups; sessions in HttpOnly, SameSite cookies with CSRF protection on every state-changing call.
- By default a service account files bugs, with create and comment rights only in the routed projects. In per-user mode, tracker tokens use the narrowest scopes (Jira `read:jira-work`, `write:jira-work`, `offline_access`; Azure DevOps `vso.work_write`), are encrypted with a key from the `SecretStore` and can be revoked by their owner.
- Evidence is scrubbed before upload with the same redaction rules as the logs, so tokens, cookies and passwords are masked in HAR files, logs and request dumps; the reviewer sees exactly what will be attached.
- Bug creation is rate-limited, and every run, decision, bug and quarantine is written to an append-only audit log.
- The console's own API and UI are tested by the framework in `apps/qa-console/tests`, in the PR lane.
- The console meets WCAG 2.2 AA: its own tests run axe-core on every screen and walk each flow with the keyboard alone. Screen text lives in one message catalog, so a team can translate it.

**Deployment.** `just console up` starts the console, a worker and PostgreSQL with Docker Compose. On localhost the first start creates a local admin, so a trial needs no identity provider; any other host requires OIDC sign-in. In the cloud it is one container image plus a managed PostgreSQL on Azure Container Apps, AWS ECS or Cloud Run, wired by the cloud plugin you kept. Section 24 estimates the cost.
