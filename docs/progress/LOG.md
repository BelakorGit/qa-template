# Log

One line per finished task, added in that task's own commit:
`- <date> <id> <title>: <summary>`. The commit gate checks the line is there.

- 2026-12-10 P0.0-01 Review and commit the builder kit by hand: first commit made, hooks load
- 2026-12-10 P0.0-02 Protect main on GitHub: ruleset on main, builder-kit required
- 2026-12-10 P0.0-03 Dry run of the task loop on a scratch branch: slugify through plan, red, green, review and gate
- 2026-12-23 P0-01 uv workspace root and package skeletons: root is the §6 workspace, qakit and sut are empty uv_build packages, add/delete-a-plugin sync proven
- 2026-12-23 P0-02 ruff and pyright with the section 22 rule sets: §22 ruff selection with narrow, reasoned hook ignores, tests/ruff.toml bans time.sleep (TID251), pyright strict on packages/ and plugins/, ruff 0.17.7 and pyright 1.1.414 as dev tools
- 2026-12-24 P0-03 Architecture contracts: import-linter, deptry and the AST test: §22 layers contract (sut over qakit), deptry at the root and per member, AST rules that qakit imports no cloud, AI or load-testing SDK and names no plugin, import-linter 2.18 and deptry 0.25.1 as dev tools
- 2026-12-24 P0-04 Typed settings with layered sources and secret references: `qakit.config.load_settings` in the §7 source order, the env TOML file follows overrides, environment and .env, errors name the exact QAKIT__ variable and never the value, `SecretRef` for secret:// passwords, capability flags in config/envs, pydantic 2.14.4 and pydantic-settings 2.16.4
- 2026-12-25 P0-05 Logging with redaction and run context: `qakit.observability` with `configure_logging` (JSON in CI, readable lines locally), run_id, worker, test_id and correlation_id on every line, `redact` masks SecretStr, SecretRef and the values of sensitive names in data, header records and text, tracebacks without local variables, structlog 26.1.0
- 2026-12-25 P0-06 pytest plugin skeleton, markers and strict config: `qakit.pytest_plugin` as a pytest11 plugin with `--env`, `--run-id` and `--ci`, type markers from the folder, `prod_safe` and `destructive` enforced at collection, a log context around each test, standard `logging` records masked, strict `[tool.pytest]` with `required_plugins`, ADR 0024 for the two `pytest.ini` files, pytest 9.2.0
- 2026-12-26 P0-07 Allure 3 baseline and the @step decorator: allure-pytest 2.16.2 writes `reports/allure-results`, emptied before each run (ADR 0026), `just report` builds and opens the Allure 3 report, `just report build` exits with the verdict of the quality gate in `allurerc.yaml`, `qakit.reporting.step` adds an Allure step and a log line with its duration and masks secrets in titles, allure 3.34.1 pinned in `package.json` and a lock file (ADR 0025), Node 22.18 or later needed
- 2026-12-26 P0-08 prek git hooks: prek 0.6.1 runs ruff, `uv lock --check`, Gitleaks and a ban on `wait_for_timeout` before each commit, installed by `just setup`; `tools/gitleaks.py` installs Gitleaks 8.30.1 by hash, checks it on every run and scans a copy of the staged files with pinned rules (ADR 0027); `bash_guard` refuses the known ways to skip or redirect the hooks
