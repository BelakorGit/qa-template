## 11. Contract and integration testing

Contracts catch breaking changes between services before any end-to-end run; integration tests then prove side effects such as database rows, messages, emails and telemetry, always by polling through ports and never by sleeping.

**Contracts**

- **Consumer-driven.** Consumer tests in `tests/contract/consumer` run against Pact Python v3's mock server; CI publishes the pacts to a Pact Broker tagged with Git SHA and branch.
- **Provider verification.** Providers verify with Pact's `Verifier` in their own pipeline, or in `tests/contract/provider` when your team owns the provider. Provider states seed data through the same service objects.
- **Release gate.** `can-i-deploy` runs against the target environment before every deployment, and deployments are recorded in the broker.
- **Schema contracts.** oasdiff blocks breaking OpenAPI changes in the provider's pull request; Schemathesis checks the running service against its own schema.
- **Event contracts.** Pact V4 message interactions cover queue and topic payloads; teams not on Pact validate events against JSON Schema or AsyncAPI.

```python
# tests/contract/consumer/test_catalog_contract.py
from pact import Pact, match

@pytest.fixture
def pact() -> Iterator[Pact]:
    pact = Pact("shop-web", "catalog-api").with_specification("V4")
    yield pact
    pact.write_file(Path(__file__).parent / "pacts")

def test_get_product(pact: Pact) -> None:
    (pact.upon_receiving("a request for product 42")
         .given("product 42 exists")
         .with_request("GET", "/products/42")
         .will_respond_with(200)
         .with_body({"id": match.int(42), "name": match.str("Desk")},
                    content_type="application/json"))
    with pact.serve() as srv:
        product = CatalogClient(str(srv.url)).get_product(42)
    assert product.name == "Desk"
```

**Integration: verifying side effects**

- `eventually()` polls with a timeout and interval, reports the last value seen when it gives up, and records each poll as an Allure sub-step.
- **Database.** Read-only SQLAlchemy 2.0 repositories from the `db-sql` plugin; testcontainers for hermetic local databases. Tests never write to shared databases except through the application.
- **Messaging.** `message_bus.wait_for(destination, match=...)` matches on the test's correlation ID; Kafka arrives through the `messaging-kafka` plugin.
- **Email and SMS.** A Mailpit container captures mail; `email_inbox.wait_for(to=..., subject=...)` returns the parsed message and its links, for sign-up and password-reset flows.
- **Files.** PDF through pypdf, Excel through openpyxl, CSV compared with tolerances.
- **Telemetry.** `telemetry.spans(trace_id)` asserts that the backend emitted the expected spans or audit events for this test. The same check proves logging and alerting requirements.

```python
order = eventually(lambda: shop.api.orders.get(order_id),
                   until=lambda o: o.status == "SHIPPED", timeout=30, interval=1)
event = message_bus.wait_for("orders.shipped",
                             match=lambda m: m.correlation_id == trace_ctx.correlation_id)
```
