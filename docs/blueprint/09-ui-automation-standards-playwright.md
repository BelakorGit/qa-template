## 9. UI automation standards (Playwright)

UI tests use Playwright's sync API through pytest-playwright, find elements the way users do, wait on state instead of time, and leave a complete evidence pack behind every failure.

**Locators**

- Priority: `get_by_role(..., name=...)`, then `get_by_label` or `get_by_placeholder`, then `get_by_test_id` (a `data-testid` contract agreed with developers), then `get_by_text`, then scoped CSS. Never XPath.
- Locators are properties on page and component objects, scoped by chaining from the component's root. Use `filter(has_text=..., has=...)` instead of indexes.

**Waiting and assertions**

- Web-first `expect(...)` assertions retry until the timeout from settings; nothing waits on a clock.
- Flows pass a plain-language message as the second argument, `expect(total, "order total updates after adding an item")`, so the failure's headline in Allure and the console says what broke in business words.
- Aria snapshots (`expect(locator).to_match_aria_snapshot(...)`, also on whole pages since 1.60) assert structure and accessible names in one readable block: menus, tables, forms.
- `page.clock` controls time-dependent UI such as countdowns and session expiry.
- When one test checks many independent fields, pytest 9 `subtests` report each failure without stopping the rest.

**Authentication and state**

- Log in once per role per xdist worker through the API, save `storage_state` to `.auth/<role>-<worker>.json`, and start every context from it.
- Passkeys use the WebAuthn virtual authenticator `browser_context.credentials` (1.61); MFA test accounts use TOTP via pyotp.
- Seed browser storage with `page.local_storage` and `page.session_storage` (1.61) instead of clicking through settings screens.

**Arrange by API, mock what you don't own**

- Create data with service objects, then open the page; verify backend effects through the API.
- `page.route` with `route.fulfill` covers third parties, error states and slow responses; `page.route_from_har` replays recorded traffic; `page.route_web_socket` handles socket flows.

**Browsers and where they run**

- PR lane: Chromium. Nightly: Firefox, WebKit, device emulation (`--device`) and branded Chrome or Edge (`--browser-channel`).
- The `browsers-grid` plugin overrides the `connect_options` fixture to reach BrowserStack, LambdaTest or a `playwright run-server` container. The container gives identical fonts and rendering on every OS, which visual tests need.
- The Python package, the Docker image tag and any remote browser server share one Playwright version, bumped together by one Renovate group.

**Evidence and debugging**

- Defaults: `--tracing retain-on-failure --video retain-on-failure --screenshot only-on-failure --full-page-screenshot`.
- At a failure, before the context closes, the evidence hook takes the page's aria snapshot in the `"ai"` mode, whose elements carry refs, and, when healing is on, the locator code Playwright gives for each interactive ref (`str(page.get_by_ref(ref).normalize())`, Playwright 1.64 to 1.65). After the context closes it attaches the trace, video, screenshot, that snapshot, `page.console_messages()`, `page.page_errors()` and failed `page.requests()` to Allure.
- `pytest --playwright-debug=cli -s` pauses at the first context and prints a `python -m playwright cli attach ...` command, so a coding agent can inspect the live page and fix a test against reality.

```python
# packages/sut/src/sut/shop/pages/login_page.py
class LoginPage(BasePage):
    path = "/login"

    @property
    def email(self) -> Locator:
        return self.page.get_by_label("Email")

    @property
    def password(self) -> Locator:
        return self.page.get_by_label("Password")

    @property
    def sign_in_button(self) -> Locator:
        return self.page.get_by_role("button", name="Sign in")

    def wait_until_ready(self) -> None:
        expect(self.sign_in_button).to_be_enabled()

    @step("Sign in as {email}")
    def sign_in(self, email: str, password: str) -> DashboardPage:
        self.email.fill(email)
        self.password.fill(password)
        self.sign_in_button.click()
        return DashboardPage(self.page).wait()
```

```python
# tests/ui/e2e/shop/checkout/test_guest_checkout.py
@pytest.mark.smoke
@pytest.mark.tms("TC-SHOP-142-01")
@allure.feature("Checkout")
def test_guest_checkout_pays_order(shop: ShopApp, product_factory) -> None:
    product = shop.api.products.create(product_factory.build(stock=5))     # arrange via API
    confirmation = shop.ui.checkout.buy_as_guest(sku=product.sku)          # act through a UI flow
    expect(confirmation.heading).to_have_text("Thank you for your order")  # assert in the UI
    order = shop.api.orders.get(confirmation.order_number())
    assert order.status == "PAID"                                          # verify the backend
```
