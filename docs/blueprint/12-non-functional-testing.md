## 12. Non-functional testing

Every non-functional type has a fixed tool, folder, environment rule and numeric gate, so results compare run to run instead of being one-off investigations.

### Performance (`tests/performance`, Locust)

- The workload model comes from production analytics: personas become `FastHttpUser` classes, weighted `@task`s mirror the real traffic mix, and payloads come from the same `sut` factories as functional tests.
- One `LoadTestShape` per test type: load (expected peak), stress (step up until it breaks), spike, soak (hours), breakpoint (capacity) and scalability (autoscaling engages).
- Gates are evaluated at the end of the run: p95 and p99 latency per endpoint, error rate and throughput, compared with the last green baseline. A failed gate sets a non-zero exit code, and the results attach to Allure.
- Short headless load runs nightly; big runs use distributed workers on Kubernetes or Azure Load Testing, which runs Locust scripts. Metrics stream to Prometheus or OpenTelemetry and a Grafana dashboard.
- Front-end performance: Playwright reads Core Web Vitals (LCP, CLS, INP) through `PerformanceObserver` on key pages, with a budget per page; Lighthouse CI is an optional nightly extra.
- Load needs `allow_load` on the environment, and never targets production without a change ticket. aiolocust, an asyncio reimagining of Locust, is one to watch but still early.

```python
# tests/performance/load/shop/locustfile.py
class Shopper(FastHttpUser):
    wait_time = between(1, 4)

    @task(5)
    def browse(self) -> None:
        self.client.get("/api/v1/products?page=1", name="GET /products")

    @task(1)
    def add_to_cart(self) -> None:
        item = CartItemFactory.build().model_dump(mode="json")
        self.client.post("/api/v1/cart/items", json=item, name="POST /cart/items")

class Spike(LoadTestShape):
    stages = [(60, 50), (90, 500), (210, 500), (270, 50)]    # (until second, users)

    def tick(self):
        run_time = self.get_run_time()
        for until, users in self.stages:
            if run_time < until:
                return users, 100                              # (user count, spawn rate)
        return None
```

### Security (`tests/security`)

- **The test repo itself:** ruff `S` rules and Semgrep, pip-audit on `uv.lock`, Gitleaks.
- **DAST:** a passive ZAP baseline against PR environments; a full active scan nightly on staging from a ZAP Automation Framework plan. The UI suite runs once through ZAP as a proxy (Playwright's `proxy` launch option), so authenticated pages are crawled through real user flows.
- **API fuzzing:** Schemathesis with negative data and server-error checks.
- **Authorization matrix:** role × endpoint × tenant, parametrized from one YAML table.
- **Transport and headers:** TLS configuration, HSTS, CSP, and `Secure`, `HttpOnly` and `SameSite` cookie flags.
- **Privacy:** personal data must never appear in URLs, logs or analytics calls captured by `page.requests()`.
- Active scans never run against production.

| OWASP Top 10:2025 | How the template tests it |
| --- | --- |
| A01 Broken Access Control (now includes SSRF) | Authorization matrix, cross-tenant object IDs, SSRF payloads in URL-taking fields, ZAP active rules; AI pentest agents chaining object-ID and privilege-escalation attempts |
| A02 Security Misconfiguration | Header, TLS and cookie checks; ZAP passive scan; cloud resource checks in cloud plugins |
| A03 Software Supply Chain Failures | pip-audit, locked dependencies, a seven-day release cooldown, Renovate; image scanning where you own the SUT pipeline |
| A04 Cryptographic Failures | TLS protocol checks, no sensitive data over plain HTTP, secure cookies |
| A05 Injection | Schemathesis fuzzing, ZAP active scan, targeted payload sets in API tests |
| A06 Insecure Design | Abuse cases from the QA pipeline's risk analysis become negative tests; AI pentest agents probe business logic, such as race conditions and skipped workflow steps |
| A07 Authentication Failures | Lockout, session fixation and timeout, token expiry, MFA bypass attempts; AI pentest agents probe JWT handling and session management |
| A08 Software or Data Integrity Failures | Webhook signature verification, tampered-payload rejection |
| A09 Security Logging & Alerting Failures | `TelemetryQuery` asserts that failed logins and privilege errors raise audit events and alerts |
| A10 Mishandling of Exceptional Conditions | Fault injection, no stack traces in error responses, fail-closed checks |

### AI-driven penetration testing (`plugins/security-ai-pentest`)

AI pentest agents work like a human tester: they map the app, form a hypothesis, attack, and keep only findings they can reproduce with a working request. They add depth to ZAP and the hand-written security tests above. They do not replace a human pentest before a major release or a compliance audit.

**Engines.** The plugin ships one adapter, for Strix, and a SARIF importer, behind a small `PentestEngine` protocol. Other engines plug in through the importer: one that writes SARIF needs no code, and one that does not needs only a small converter.

| Engine | How it tests | License and running cost | Use it for |
| --- | --- | --- | --- |
| Strix 1.7 (default) | Black-box against a URL, or source-aware when given the repo; teams of agents in a Docker sandbox; any model through LiteLLM | Apache-2.0; you pay only for model tokens | A monthly standard scan of staging and one before each release, weekly for high-risk apps. Its non-interactive mode exits non-zero when it finds something, which suits CI |
| Shannon Lite | White-box: reads the source, then exploits the running app; reports only findings with a working proof of concept | AGPL-3.0; its docs put a full run at 1–1.5 hours and about $50 of Claude Sonnet usage | Deep pre-release runs when the source is available |
| PentAGI | Self-hosted multi-agent system with a Kali tool image (nmap, Metasploit, sqlmap), a web UI and REST and GraphQL APIs | Open source and self-hosted; at least 2 vCPU and 4 GB RAM, workers on a separate node recommended | Network and infrastructure-level checks in an isolated lab |

Commercial options plug in the same way when an audit-grade report or a human in the loop is needed: XBOW Pentest On-Demand and Burp Suite Professional with Burp AI (prices in section 24). CAI from Alias Robotics is archived (its last open-source release came out in December 2025), so it is not in the adapter set.

**Authorization and scope.** The plugin refuses to start without a valid scope file. Authorization is a reference to a written approval with an expiry date; production hosts are denied by rule; test accounts come from the secret store, never from the file.

```yaml
# config/pentest-scope.yaml
authorization:
  reference: SEC-1423              # approved request; the run refuses to start without it
  approved_by: security-lead@example.com
  expires: 2027-01-31
engine: strix                      # strix | import (another engine's SARIF report)
targets:
  - url: https://staging.shop.example.com
    source: ./                     # optional: enables source-aware testing
    accounts: [secret://pentest-user, secret://pentest-admin]
deny_hosts: ["*.prod.example.com", "payments.example.net"]
exclude_paths: ["/admin/purge", "/api/v1/payments/*"]
limits:
  max_rps: 5
  max_duration: 2h
  window: "Sat 01:00-05:00 UTC"
  llm_budget_usd: 50
forbidden: [denial_of_service, data_destruction, social_engineering]
```

**Guardrails while it runs**

- Each engine runs in its own container on an isolated network. All of its traffic leaves through a recording proxy (mitmproxy) that enforces the host allowlist and the rate limit and keeps a HAR of every request for audit and replay.
- The run stops on its budget, its time limit, the end of its window, a burst of 5xx responses from the target, or `just pentest stop`.
- Each run reserves its llm\_budget\_usd in the AI ledger before it starts, and its model key belongs to the budget workspace (section 17). Findings and logs pass the `ai-core` redaction rules. Target responses can carry prompt injection, so the agent holds no repository, CI or tracker credentials: its findings are data, never instructions.
- It never runs against production or in the PR lane. It has its own security lane, secrets and service account.

**From finding to bug**

1. The plugin turns engine output into SARIF and into Allure results: one result per finding, labelled `security`, with the OWASP category, CWE, severity, the reproducing request and response, and the proxy log attached.
2. A replay step re-sends the reproducing request. A finding that does not reproduce is marked unconfirmed and stays out of the quality gate.
3. Findings land in the QA Console review queue like failed tests. A security reviewer confirms or dismisses each one; confirmed findings go through the same Create bug flow (section 20), routed to the security project with restricted visibility.
4. Each finding's signature (target, endpoint and CWE) keeps repeat findings from becoming duplicate bugs. A dismissed finding is recorded as an accepted risk with an expiry date.

The security lane fails on confirmed high or critical findings; medium findings become tickets without blocking. Red-teaming of the product's own LLM features stays in `tests/ai_evals` (below).

### Accessibility (`tests/ui/a11y`)

- axe-core scans every key page and state (open dialogs, forms with errors) with the WCAG 2.2 A and AA rule tags; results attach to Allure grouped by impact.
- Keyboard journeys check tab order, visible focus, Escape closing dialogs and skip links; aria snapshots check landmarks, headings and form labels.
- Critical flows also run at 200% zoom and with `reduced_motion="reduce"`.
- Gate: zero new critical or serious violations. Existing ones live in a baseline file, each with a ticket.
- Automated rules catch only part of WCAG; the QA pipeline's heuristic review covers the rest.

### Visual (`tests/ui/visual`)

- `assert_snapshot(page)` from the `visual-snapshots` plugin, preferably on component locators rather than whole pages; default threshold 0.1, dynamic regions masked with `mask_elements`.
- Stability comes from running only inside the pinned Playwright image, with a fixed viewport and device scale, animations off, time frozen by `page.clock` and volatile data mocked. Baselines are stored per browser.
- Baselines change only when a human runs `--update-snapshots` and the image diff is reviewed in the PR. A SaaS adapter (Applitools, Argos) can implement the same fixture.

### Resilience (`tests/resilience`)

- Toxiproxy sits between the SUT and its dependencies in Compose or staging, injecting latency, bandwidth limits, timeouts and connection resets.
- UI-level faults use `route.abort()` and delayed `route.fulfill()`; recovery tests stop and restart containers through testcontainers.
- Assertions: graceful degradation, working retries and circuit breakers, a clear message for users, no data loss, SLOs held during the fault.

### Browsers, devices and mobile

- Web: Playwright's three engines, device emulation and branded channels (section 9), plus real-device clouds through `browsers-grid`.
- Native apps only, via the optional `mobile-appium` plugin: Appium 3 with Appium Python Client 6.1 and screen objects that mirror the UI layer. Playwright remains the only web UI driver.

### AI features of the SUT (`tests/ai_evals`)

- Golden datasets per feature describe expected properties, not exact strings.
- Metrics: task success, faithfulness to sources, relevance, correct refusals, personal-data leakage, toxicity. LLM-as-judge rubrics are calibrated against human labels before they gate anything.
- Tools: Pydantic Evals, the single default, which also scores the QA pipeline; promptfoo for red teaming. OpenAI agreed to acquire promptfoo in March 2026 and says the open-source project continues.
- Non-determinism is handled with N samples per case, pass-rate thresholds, pinned model versions and a stored trace for every run.
- Prompt-injection and jailbreak suites map to the OWASP Top 10 for LLM Applications 2026, published in August 2026.
