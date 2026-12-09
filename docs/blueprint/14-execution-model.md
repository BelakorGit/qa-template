## 14. Execution model

Selection, parallelism and retries are policy, not ad-hoc flags: markers say what a test is, run profiles say what runs where (section 16), and hooks enforce both at collection time.

| Marker | Meaning | Set by | Effect |
| --- | --- | --- | --- |
| Test type (`ui`, `api`, `contract`, `integration`, `perf`, `security`, `a11y`, `visual`, `resilience`, `mobile`, `ai_eval`, `synthetic`) | What kind of test | Collection hook, from the folder | Lane selection, Allure layer label |
| `smoke`, `regression` | Scope | Author | Lane selection |
| `prod_safe` | Read-only, safe against production | Author | The only tests allowed when `env=prod` |
| `destructive` | Changes shared state or configuration | Author | Deselected unless `allow_destructive` |
| `requires(Port)` | Needs a plugin capability | Author, or inferred from fixtures | Skipped with a reason when absent |
| `flaky(reruns=2, only_rerun=[...])` | Known transient infrastructure issue | Author, with a ticket | Rejected unless `only_rerun` is scoped |
| `quarantine("BUG-123")` | Flaky beyond policy | Triage | Leaves gating lanes, runs in a non-blocking lane |
| `owner`, `tms`, `issue`, `feature` | Metadata | Author | Allure labels and links; feature-flag skip |
| `xdist_group("name")` | Shares a scarce resource | Author | Runs serially on one worker |

```toml
# pyproject.toml (excerpt)
[tool.pytest]
minversion = "9.0"
strict = true                     # strict config, markers, parametrization IDs and xfail
testpaths = ["tests"]
addopts = [
    "-ra",
    "--import-mode=importlib",
    "--alluredir=reports/allure-results",
    "--tracing=retain-on-failure",
    "--video=retain-on-failure",
    "--screenshot=only-on-failure",
]
markers = [
    "smoke: minimal critical-path checks",
    "regression: full functional coverage",
    "prod_safe: read-only, safe against production",
    "destructive: changes shared state; needs allow_destructive",
    "quarantine(ticket): known flaky, excluded from gating lanes",
    "requires(port): needs a capability provided by a plugin",
    "owner(team): owning team",
    "tms(case_id): manual test case this test automates",
    "issue(bug_id): known defect linked to this test",
    "feature(flag): runs only when the feature flag is on",
]                                 # test-type markers are registered by the qakit plugin
```

**Parallelism**

- Locally and in CI: `-n auto --dist loadgroup`; tests that share a scarce resource declare `xdist_group`.
- Across CI machines: pytest-split with `--splits N --group i`, using durations refreshed nightly with `--store-durations`.
- pytest-split's default `duration_based_chunks` algorithm is incompatible with order randomization, so CI uses `--splitting-algorithm least_duration`, and all shards of one run share a pytest-randomly seed (`--randomly-seed=<run id>`). Every shard then computes the same split, and no test is skipped or run twice.
- One browser per worker, one context per test. Expensive one-time setup (reference data, auth states) runs once per run behind a file lock in the shared temp directory.
- Selective reruns: Allure adaptors read a `testplan.json` (the format `allure testplan` writes) from the path in `ALLURE_TESTPLAN_PATH` and run only those tests, so a lane can rerun exactly the failed or impacted ones. Other CLI filters override the plan.
- Impact selection (opt-in): pytest-impacted follows imports from the files a pull request changes to the tests that use them, and selects every test when `conftest.py`, `uv.lock` or `pyproject.toml` changes. The PR lane adds those tests to smoke, so a page-object change is proven before merge without a full run; a change that selects everything falls back to smoke and leaves the rest to main. pytest-testmon is more precise but heavier, because it tracks coverage.

**Retries and flakiness**

- Reruns happen only for transient infrastructure errors (network timeouts, 502, 503, 504) via `--only-rerun`, and every retry shows in Allure's retries view with its own trace, video and screenshot, which pytest-playwright 0.10 keeps apart per attempt.
- A test that passes only on retry is flagged by Allure's history and stability analysis.
- Policy: a flaky test is quarantined within one working day with a ticket, then fixed or deleted within two sprints.
- New or changed tests run ten times (pytest-repeat) in the nightly lane before they may gate pull requests.

**Timeouts.** pytest-timeout sets a ceiling per test type (30 s for API, 180 s for UI). Playwright action, navigation and `expect` timeouts come from settings; per-call overrides need a comment explaining why.

**One command surface**

Plain pytest works unchanged. Every default lives in `pyproject.toml`, so `pytest`, the IDE's test runner and pytest-playwright's own options (`--headed`, `--browser`, `--slowmo`) behave as in any pytest-playwright project, and each recipe prints the command it runs. `just` only saves typing; it installs with `uv tool install rust-just` on Windows, macOS and Linux.

```text
just setup                   # first run: sync, Chromium, pre-commit hooks, .env from the example
just sync                    # uv sync --all-packages
just check                   # ruff, pyright, import-linter, framework_tests
just test ui -m smoke        # any pytest arguments after the test type
just test api --env staging
just new page checkout       # scaffold a page object; also component, flow, service, test
just record /checkout        # Playwright's recorder, signed in, writing pytest code
just debug -k guest_checkout # one test, headed and slowed, with the Playwright Inspector
just trace                   # open the newest failure's trace
just watch                   # re-run the tests you are editing on every save
just fix                     # ruff fixes and formatting
just snapshots               # review and update visual baselines and inline snapshots
just data order-shipped      # create test data from a recipe, as the console does
just run checkout-smoke      # a run profile from config/run-profiles/, as the QA Console starts it
just qa SHOP-142             # the QA pipeline for one story, lite profile
just perf spike              # Locust with the Spike shape
just pentest --engine strix  # AI pentest inside config/pentest-scope.yaml
just report                  # build and open the Allure 3 report
just ci-shard regression     # exactly what every CI vendor calls (section 16)
just console up              # QA Console + PostgreSQL in Docker Compose
just doctor                  # settings, browsers, SUT reachability, plugin health
just gen-models              # regenerate pydantic models from OpenAPI
just ai-sync                 # render rules, skills, subagents and MCP config for the enabled agents
just agent generate_test TC-SHOP-142-03   # one headless coding-agent job (section 17)
just budget                  # AI spend this month, by feature
```

### Daily workflow for automation QAs

Each common task is one command, and each command writes code that already follows the conventions in sections 8 and 9. Automation QAs work in `packages/sut` and `tests/`; the kernel, ports and plugins are framework code they rarely need to open.

- **Scaffold.** `just new page checkout` writes a page object with typed locator properties, `wait_until_ready()` and `@step` actions, registers it in the app facade and adds a smoke test with its markers. `component`, `flow`, `service` and `test` work the same way, from templates in `tools/scaffold/`.
- **Record.** `just record /checkout` opens Playwright's recorder against the configured environment, signed in from the saved role state, and writes pytest code (`playwright codegen --target python-pytest --test-id-attribute data-testid`). The recorder picks role, text and test-id locators first and adds assertions from its toolbar. The recording is a draft: the `add-page-object` skill, or the author, moves its locators into page objects and its steps into a flow.
- **Debug.** `just debug -k <test>` runs one test headed and slowed down, in a fixed order on one worker, with the Playwright Inspector open (`PWDEBUG=1`), and pauses at a failure so the page can be inspected. `just trace` opens the newest failure's trace. Playwright's UI mode and its VS Code extension serve the JavaScript test runner only, so Python authors debug this way or from their IDE.
- **Watch.** `just watch` (pytest-watcher) re-runs the tests you are editing on every save, on Windows, macOS and Linux.
- **Reproduce.** Every failed test carries the exact command that replays it: environment, browser, seed and test ID (section 15).
- **Tidy and update.** `just fix` applies ruff fixes and formatting. `just snapshots` shows changed visual baselines and inline snapshots and updates only the ones the author accepts.
- **Editor setup in the repository.** `.vscode/` holds settings, recommended extensions and launch configurations such as "Debug this test, headed"; `.run/` holds the same for PyCharm, whose Test Automation plugin adds locator picking for Playwright.
- **Examples.** The demo app's tests are the examples gallery: one test per pattern and test type, kept green in CI and included in the docs, so the code a reader copies is code that runs.
