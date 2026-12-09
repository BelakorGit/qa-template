## 8. Design patterns and banned anti-patterns

Twelve patterns are used from day one, each with one home and one job; four more wait until a team needs them, and nothing else is used. Full Screenplay was considered and rejected: the Flows layer gives the same reuse with far less ceremony. Gherkin is optional for the same reason: QA pipeline cases can be exported as Gherkin and bound to flows with pytest-bdd when stakeholders want it, but plain pytest over flows is the default.

| Pattern | Lives in | Its one job |
| --- | --- | --- |
| Layered architecture | Whole repo | Tests read like specifications; changes stay local to one layer |
| Plugins with ports and adapters | `qakit.plugins`, `qakit.ports`, `plugins/*` | Add, swap or delete a capability without editing core or tests |
| Facade | `qakit.api`, `sut.<app>.app` (`ShopApp.ui`, `ShopApp.api`) | One import surface for plugins; one entry object per app for tests |
| Page Object + Component Object | `sut/<app>/pages`, `components`; `BasePage.open()` then `wait_until_ready()` | One home per screen and widget for locators and actions; every page is ready before it is used |
| Flows (task layer) | `sut/<app>/flows` | Business steps ("buy as guest") reused by UI tests, perf scenarios and agents |
| Service Object | `sut/<app>/api` | Typed calls per API resource; no raw HTTP in tests |
| Fixtures as dependency injection | pytest plugins | Lifecycle and scope (session, worker, test) in one place |
| Factory | polyfactory data factories, browser and HTTP clients | Construction rules in one place |
| Strategy | Auth: OAuth client credentials, session cookie, API key, mTLS | Swap behaviour by configuration |
| Decorator | `@step` (Allure step + log + timing) | Cross-cutting concerns without clutter |
| Unit of Work | `ResourceTracker` behind the `cleanup` fixture | Delete created data in reverse order, even after failures |
| Observer + Null Object | pytest and pluggy hooks; no-op notifier and telemetry | Reporting, notification and AI triage without coupling or `if plugin_installed:` branches |

**Only when a team needs it**

- Builder, when a factory call for a deep aggregate needs more than a few overrides.
- Repository, with the `db-sql` plugin, for read-only verification queries.
- Gherkin through pytest-bdd, when stakeholders read or write the specs.
- Durable execution (Temporal or DBOS through Pydantic AI), when QA pipeline sessions run for hours.

**Banned, and how the ban is enforced**

| Anti-pattern | Do this instead | Enforced by |
| --- | --- | --- |
| `time.sleep`, `page.wait_for_timeout` | `expect(...)`, `eventually()` | ruff `banned-api` (TID251) in `tests/ruff.toml`; a pygrep hook in prek |
| XPath or position-based CSS locators | Role, label or `data-testid` locators | Semgrep rule; review skill |
| Business assertions inside page objects | Assert in tests; page objects only wait for readiness | `AGENTS.md`; review skill |
| Tests that depend on order or share mutable state | Self-contained arrange via API and factories; worker-scoped resources and unique names | pytest-randomly and xdist in every lane; a lockfile test rejects `pytest-order` and `pytest-dependency` |
| Hard-coded URLs, credentials or environment checks | Settings and markers | Gitleaks; Semgrep rule |
| Raw HTTP or cloud SDK calls in tests | Service objects and ports | `httpx2` and cloud SDK modules banned in `tests/ruff.toml` |
| Blanket retries that hide flakiness | Targeted `only_rerun` plus quarantine with a ticket | Rerun policy hook rejects unscoped `flaky` markers |
| Catch-all `conftest.py` | Small plugin modules with focused fixtures | Ruff complexity rules; review skill |
