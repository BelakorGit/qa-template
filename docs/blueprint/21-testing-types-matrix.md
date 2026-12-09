## 21. Testing types matrix

Twenty-three test types cover all nine product-quality characteristics of ISO/IEC 25010:2023; each type has one folder, one main tool, a cadence and a gate.

| Test type | ISO/IEC 25010:2023 characteristic | Main tool | Folder | Cadence | Gate |
| --- | --- | --- | --- | --- | --- |
| Smoke | Functional suitability | `smoke` marker | Across folders | Every PR and deploy | 100% pass |
| API functional | Functional suitability | httpx2 + pydantic service objects; the MCP SDK client and page.webmcp for agent tools | `tests/api` | PR, main | No failures |
| UI end-to-end | Functional suitability | Playwright | `tests/ui/e2e` | PR (smoke), main | No failures |
| Contract | Compatibility | Pact v3, oasdiff | `tests/contract` | PR, release | `can-i-deploy` green |
| Integration | Functional suitability, Compatibility | testcontainers, ports | `tests/integration` | Main | No failures |
| Property-based and fuzz | Reliability, Security | Schemathesis, Hypothesis | `tests/api`, `tests/security/fuzz` | Nightly | No 5xx; schema conformance |
| Visual regression | Interaction capability | `visual-snapshots` plugin | `tests/ui/visual` | Main, nightly | Only approved baselines |
| Accessibility | Interaction capability | axe-core, aria snapshots, keyboard flows | `tests/ui/a11y` | PR (key pages), nightly | 0 new critical or serious |
| Cross-browser and devices | Compatibility, Flexibility | Playwright engines, `browsers-grid` | All UI folders | Nightly | No failures |
| Localization | Interaction capability, Flexibility | Playwright locale and time-zone emulation | `tests/ui/i18n` | Nightly | No failures |
| Load, stress, spike, soak, breakpoint | Performance efficiency, Flexibility | Locust | `tests/performance/load` | Nightly, weekly, release | SLOs met |
| Front-end performance | Performance efficiency | Playwright Web Vitals, Lighthouse CI | `tests/performance/frontend` | Nightly | Budgets met |
| Security: DAST, authorization, headers | Security | ZAP, authorization matrix | `tests/security` | Nightly, never production | 0 high findings |
| AI pentest | Security | Strix inside the scope file; other engines through SARIF import | `plugins/security-ai-pentest` | Monthly and before each release (weekly for high-risk apps), never production | 0 confirmed high or critical |
| Resilience | Reliability, Safety | Toxiproxy, route faults | `tests/resilience` | Weekly | SLOs held under fault; fails safe |
| Data quality | Functional suitability | pandera | `tests/data_quality` | Every data-pipeline run | All rules pass |
| AI-feature evals | Functional suitability, Security, Safety | Pydantic Evals, red-team suites | `tests/ai_evals` | Nightly and on prompt or model change | Metric thresholds |
| Native mobile (optional) | Compatibility | Appium 3 | `tests/mobile` | Nightly | No failures |
| Synthetic monitoring | Reliability | `prod_safe` subset | `tests/synthetic` | Every 15 min | Alert after 2 failures |
| Exploratory | All nine | QA pipeline explorer + people | `qa_pipeline/workspace` | Per story | Charters done, bugs triaged |
| Heuristic usability review | Interaction capability | QA pipeline critic + people | `qa_pipeline/workspace` | Per story | Findings triaged |
| Manual-assisted runs | Functional suitability, Interaction capability | QA Console run profiles + people | `config/run-profiles` | On demand | Every failure decided |
| Framework self-tests | Maintainability (of the test code) | pytest, mutmut | `framework_tests` | Every PR | 100% pass; 90%+ core coverage |

Maintainability of the product itself belongs to development through static analysis and code review; in this template it applies to the test code.
