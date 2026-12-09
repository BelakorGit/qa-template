## 15. Reporting and observability

Allure is the single source of truth for results. Every test emits labels, steps and evidence through allure-pytest, and Allure Report 3 turns runs into history, stability analysis, quality gates and agent-readable output.

**From test to published report**

1. allure-pytest writes `reports/allure-results` on every shard.
2. A merge job collects the shards and restores the history file from the last published run.
3. `allure generate` builds the report and evaluates the quality gate; locally, `allure run -- pytest ...` does both around a test command.
4. The `ReportHost` port publishes it (GitHub or GitLab Pages, Blob static website, S3 or Cloud Storage), and the link goes to the PR, the chat channel and the run summary.

| Allure label | Comes from | Example |
| --- | --- | --- |
| `epic` | App package under test | Shop |
| `feature` | `@allure.feature` or the feature folder | Checkout |
| `story` | User story key and title | SHOP-142 Guest checkout |
| `severity` | Author: blocker, critical, normal, minor, trivial | critical |
| `layer` / `parentSuite` | Test type, from the folder | ui |
| `owner` | `owner` marker, else CODEOWNERS | team-payments |
| `tag` | Markers | smoke, prod\_safe |
| `tms` link | `tms` marker → QA pipeline test case | TC-SHOP-142-01 |
| `issue` link | `issue` marker | BUG-981 |
| Environment | Allure 3 environments | staging · chromium |

```yaml
# allurerc.yaml
name: "QA Platform"
output: "./reports/allure-report"
historyPath: "./reports/history.jsonl"
qualityGate:
  rules:
    - maxFailures: 0
      minTestsCount: 30       # also catches "0 tests collected" accidents
```

**Steps and evidence**

- `@step` decorates flows, page-object actions and service calls, not every click, so a report reads like the test's story.
- A test's docstring becomes its Allure description, written in plain words ("A guest can pay for an order by card"), so a manual tester reading a failure first sees what the test checks.
- Every failed test carries a Reproduce block with the exact command, such as `just test ui --env staging --browser webkit --randomly-seed 4821 -k test_guest_checkout_pays_order`; the console shows it with a copy button.
- Each HTTP exchange is a step with a cURL reproduction and masked bodies.
- Every failure carries the Playwright trace, video, screenshot, page aria snapshot, console and page errors, failed network requests, the test's own logs and a link to the backend trace.

**Categories, gates and agents**

- Every failure gets one of four kinds, the same list everywhere: Allure categories sort by it, AI triage proposes it and a person in the console confirms it. The kinds are product bug (assertion failures), test defect (locators, waits), environment issue (5xx, DNS, connection refused) and known issue, which Allure 3 resolves from `known-issues.json`.
- Two keys identify a failure. Its **signature** is the normalized error (IDs, numbers, URLs and times masked) plus the `sut` or test frame that raised it; failures with one signature share one cause, one review decision and one bug. Its **fingerprint** is the test ID plus the signature; it follows one test's failure across runs, for history, flaky detection and the AI result cache.
- Quality-gate rules include `maxFailures`, `minTestsCount`, `successRate`, `newTests`, `maxDuration`, `allTestsContainEnv`, `environmentsTested` and metric thresholds. Each CI lane sets its own. qakit report gate turns the verdict into an exit code, and the CI plugin you kept shows it the vendor's native way: a GitHub check run, an Azure DevOps pull request status, a GitLab merge request test report or a Bitbucket Code Insights report.
- Agent Mode (Allure 3.12+): `allure agent -- pytest tests/ui -m smoke` writes an `index.md` plus per-test steps, attachments and logs for coding agents; `allure agent inspect reports/allure-results` builds the same from saved results. The triage and healer skills read this instead of raw terminal output.

**Logs, traces and metrics**

- structlog writes JSON in CI and readable console output locally. Every line carries run ID, worker, test ID and correlation ID; a processor masks secrets. Each failing test gets its own log slice attached.
- Each test opens a W3C trace context. `traceparent` goes on every API call and, through `page.route` limited to SUT hosts, on browser requests. `TelemetryQuery.link(trace_id)` turns it into an APM deep link on the failure.
- Run metrics (duration per lane, pass rate, retry rate, flaky count) come from Allure's JSONL history and can be pushed to Prometheus or OpenTelemetry for trend dashboards.
- AI calls can also emit OpenTelemetry spans through Pydantic AI's instrumentation (off by default). The `gen_ai.*` conventions are still in Development status and moved to their own repository in June 2026, so the template pins the convention version, and money stays in the budget ledger rather than in span attributes.

**Notifications.** Notifier plugins implement `qakit_report_ready` and message only on failure or a state change. Teams uses Workflows webhooks with Adaptive Cards, because Office 365 connectors were switched off in May 2026; Slack uses an incoming webhook or app. JUnit XML is also written for CI-native test annotations, and pytest-playwright 0.10 adds each kept trace, video and screenshot to it as a property. Manual and automated results already share one Allure report (section 20).
