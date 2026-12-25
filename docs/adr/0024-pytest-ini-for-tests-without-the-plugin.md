---
status: accepted            # proposed | accepted | superseded by NNNN
date: 2026-12-25
deciders: [BelakorGit]
---
# 0024 A pytest.ini for the test suites that run without the qakit plugin

## Context
§14 says "Every default lives in `pyproject.toml`". P0-06 makes qakit a `pytest11` plugin, and pytest loads such a
plugin in every run of an environment that has qakit installed. The plugin is meant for product tests in `tests/`:
it needs the settings of an app under test, applies the environment's marker policy and opens a log context around
each test.

Two suites in this repository aren't product tests: `framework_tests/`, which tests qakit itself, and
`.claude/hooks/tests/`, which tests the builder kit. With only the root `pyproject.toml`, measured on 2026-12-25 with
pytest 9.2.0:
- two tests of `qakit.observability` fail, because the plugin's log context is already open around them;
- six test files of the kit can't be imported, because `--import-mode=importlib` breaks `from conftest import ...`;
- with `QAKIT__ENV=prod`, the policy would deselect the framework's own tests, which touch no environment.

pytest reads one configuration file per run, the nearest one above the tests it is given, and doesn't merge files.

## Options
- **A `pytest.ini` in each of the two folders**, with `-p no:qakit`. A plain `pytest framework_tests` and the IDE's
  test runner work without extra arguments. The `strict` and `minversion` settings are repeated, so they can drift from
  the root table.
- **`-p no:qakit` in the `just` recipes.** Keeps one configuration file, but plain pytest, the IDE and `just verify`,
  which builds its own command, would still fail. §14 wants plain pytest to work unchanged.
- **The plugin acts only on tests under `tests/`.** Needs no extra file, but a test in any other folder would run in
  production without the `prod_safe` check. The policy has to cover every test it isn't told to leave alone.
- **Change the existing tests to live with the plugin.** The kit's tests would then depend on the product's settings,
  and `QAKIT__ENV=prod` would still deselect the framework's tests.

## Decision
A `pytest.ini` in `framework_tests/` and one in `.claude/hooks/tests/`. Each switches the qakit plugin off and repeats
`strict = true`; the kit's also uses `--import-mode=prepend`. It is the only option that keeps plain pytest working and
the production policy closed by default. Product tests take every default from `pyproject.toml`, as before.

## Consequences
- Easier: both suites run without an app's settings, whatever `QAKIT__ENV` says.
- Harder: a change to `[tool.pytest]` that should reach these suites is made in three places. The options that later
  tasks add there, such as those for Allure and Playwright, don't reach them, which is intended.
- One run over both `framework_tests/` and `tests/` uses the root file, with the plugin on, so the two are run
  separately. Tests of the plugin itself start pytest in a process of their own.
- Watch: a pytest configuration file closer to the tests than the root `pyproject.toml` replaces the root configuration
  for those tests, `required_plugins` included. One added near product tests would switch off strict mode and the check
  that the qakit plugin is loaded. So `policy.toml` guards pytest configuration files, such as `**/pytest.ini`, and a
  person approves each one. BelakorGit adds that guard after P0-06 is merged; until then only the kit's file is
  guarded, by `.claude/**`.

## Blueprint change
§14, "One command surface". Replace:

> Plain pytest works unchanged. Every default lives in `pyproject.toml`, so `pytest`, the IDE's test runner

with:

> Plain pytest works unchanged. Every default for product tests lives in `pyproject.toml` (`framework_tests/` and the
> builder kit's tests have a `pytest.ini` that switches the qakit plugin off, ADR 0024), so `pytest`, the IDE's test runner

§22, the list of decisions: add ADR 0024, "A `pytest.ini` for the test suites that run without the qakit plugin".
