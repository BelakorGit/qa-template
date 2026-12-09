## 10. API automation standards

API tests call typed service objects built on one HTTP adapter, so every request is authenticated, correlated, logged to Allure and validated against a pydantic model with no boilerplate in the test.

**The HTTP adapter (`qakit.http`)**

- Wraps one `httpx2.Client` per app with base URL and timeouts from settings.
- Auth strategies: OAuth2 client credentials, user session token, API key, mTLS. Tokens are cached per worker and refreshed before expiry.
- Event hooks record each exchange as an Allure step: method, URL, status, duration, a cURL reproduction, and masked request and response bodies.
- Every call carries `traceparent` and `x-test-id` headers (section 15).
- Retries apply only to idempotent methods, only on connection errors and 502, 503 or 504, with backoff. Never on 4xx.

**Service objects and models**

- One service per resource (`ProductsApi`, `OrdersApi`), reached through the app facade as `shop.api.products`.
- Models are generated from OpenAPI with datamodel-code-generator into `models/_generated.py` (`just gen-models`); hand-written domain models extend them.
- Strictness follows purpose: schema and contract tests use `extra="forbid"` to catch undocumented fields; functional tests ignore extras to stay robust.
- `self.expect(response, status, Model)` checks the status, parses with `model_validate_json` and fails with status, body excerpt and correlation ID.
- `*_raw` methods return the response untouched, for negative tests.

**Assertions.** Validate the model, then assert fields directly. dirty-equals handles dynamic values (`IsUUID`, `IsDatetime`, `IsPartialDict`); inline-snapshot keeps large stable payloads reviewable in diffs.

```python
# packages/sut/src/sut/shop/api/products.py
class ProductsApi(ApiService):
    base = "/api/v1/products"

    def create(self, body: ProductIn) -> Product:
        response = self.http.post(self.base, json=body.model_dump(mode="json"))
        return self.expect(response, 201, Product)

    def get(self, product_id: UUID) -> Product:
        return self.expect(self.http.get(f"{self.base}/{product_id}"), 200, Product)

    def create_raw(self, payload: dict[str, object]) -> Response:   # negative tests
        return self.http.post(self.base, json=payload)
```

```python
# tests/api/rest/shop/products/test_create_product.py
def test_create_product_returns_server_fields(shop: ShopApp, product_factory) -> None:
    created = shop.api.products.create(product_factory.build(name="Desk"))
    assert created.model_dump() == IsPartialDict(name="Desk", id=IsUUID, created_at=IsDatetime)

@pytest.mark.parametrize("price", [-1, 0, 1_000_001])   # rule: 1 <= price <= 1,000,000
def test_create_product_rejects_out_of_range_price(shop: ShopApp, price: int) -> None:
    response = shop.api.products.create_raw({"name": "Desk", "price": price})
    assert response.status_code == 422
```

**Minimum coverage per endpoint**

| Area | Cases |
| --- | --- |
| Happy path | Every documented 2xx response |
| Validation | Missing required field, wrong type, boundary values: 400 or 422 with a schema-valid error body |
| Authentication | No token, expired token, wrong audience: 401 |
| Authorization | Every role in the authorization matrix; another tenant's object ID (BOLA): 403 or 404 |
| Not found | Unknown or deleted ID: 404 |
| Idempotency and concurrency | Repeated PUT and DELETE; stale ETag: 409 or 412 |
| Collections | Page limits, sorting, filtering, empty results |
| Limits | Oversized payload: 413; rate limit: 429 with `Retry-After` |
| Content | Content negotiation, Unicode, time zones |

**Generated and stateful cases.** Schemathesis loads the OpenAPI schema with `schemathesis.openapi.from_url(...)`; `@schema.parametrize()` with `case.call_and_validate()` generates many cases per operation, and `schema.as_state_machine()` explores create, read and delete sequences. Hypothesis strategies cover domain-specific inputs in hand-written tests.

**Other protocols.** GraphQL keeps queries in `.graphql` files with typed responses and asserts on `errors`. gRPC uses generated stubs plus an interceptor that logs to Allure. WebSocket and SSE use an async helper with timeouts and message matchers. File transfer covers multipart upload and streamed download with checksums.

**Agent-facing interfaces.** When the product exposes tools to AI agents, they are tested like any other API. An MCP server the product ships is tested in `tests/api/mcp` through the MCP Python SDK's client: tool list, input schemas, permissions and errors. WebMCP tools that a page registers for browser agents are listed and called through `page.webmcp.tools()` and `page.webmcp.call_tool()` (Playwright 1.64). Tool descriptions become prompt text in someone else's agent, so the prompt-injection suites in `tests/ai_evals` read them too.
