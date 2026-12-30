# Phase 0 exit gate

**Status: BLOCKED (draft, 2026-12-30).** The whole-phase review left 8 blockers and 7 majors open, one of the blockers
unconfirmed. The person decides where they are fixed. Judged: main at c9dfb87; the phase's diff is `1c41a6b..c9dfb87`.

## Checks

| Check | Command | Result |
| --- | --- | --- |
| Tasks done | `python3 .claude/hooks/checks.py phase 0` | P0-01 to P0-12 done |
| `just check` in CI on main | `gh run view 52455061720` | green at c9dfb87 (workflow `check`, then the history scan) |
| Builder kit in CI | `gh run view 52455061737` | green at c9dfb87 (`claude-config`) |
| Windows in CI | `gh run view 52455149280` | green at c9dfb87 (`check-windows`, by hand); 287 passed, 5 planned skips, as the person read it |
| Runner image in CI | `gh run view 52448504158` | green at c572738; nothing in its path filter changed up to c9dfb87 |
| `just check` three times | verifier, 2026-12-30 | NOT PROVEN: in each run 292 framework tests and 337 kit tests passed and the static checks were clean, but the exit codes weren't captured, so its verdict was `fail`. In each, the sandbox refused a connection to registry.npmjs.org. To repeat after the fixes, with exit codes |
| `qakit doctor` on a fresh clone | `git clone` from GitHub, then `uv run --directory <clone> qakit doctor` | exit 0 at c9dfb87, without `just setup`; uv's cache was warm |
| Kernel coverage, mutmut | not run | the skill starts them at phase 1, and pytest-cov and mutmut aren't installed |
| Removal matrix | not run | starts at phase 3 |
| Superseded run cancelled | not shown | #25 and #27 were closed and new pull requests opened, so no two runs shared a group; tests pin the settings |

## Whole-phase review

`record.py` keeps one record per reviewer and diff, so this table is the only place with every verdict.

| Part | code-reviewer | pattern-reviewer | security-reviewer |
| --- | --- | --- | --- |
| A: `packages/`, `config/` | changes requested: 1 blocker, 1 minor | changes requested: 1 blocker, 1 minor | pass, 2 minors |
| B1: tests of docker, git_hooks, ci, recipes | pass, 4 minors | pass, 5 minors | – |
| B2: the other framework tests | changes requested: 1 major, 5 minors | pass, 6 minors | – |
| C: `.claude/`, `CLAUDE.md` | changes requested: 2 blockers, 7 majors, 5 minors | changes requested: 2 blockers, 11 minors | changes requested: 5 blockers, 2 majors, 1 minor |
| D: CI, `justfile`, `tools/`, `docker/`, root | changes requested: 1 blocker, 3 minors | pass, 4 minors | pass, 3 minors |
| E: `docs/`, `AGENTS.md` | pass, 9 minors | pass, 6 minors | – |

Every reviewer reported reading all of its part. Where reviewers rated one finding differently, the highest rating stands.
"Read" means the main session found it in the code as described, without running it.

### Blockers

| # | Where | Finding | Evidence |
| --- | --- | --- | --- |
| 1 | `packages/qakit/src/qakit/config/settings.py:215` | Section 7 says `env` in TOML or a secret store stops the session. It is ignored when an option, variable or `.env` sets `env`, and `local` is always accepted. No run gets another environment's flags. Rated minor by two of the four reviewers who found it. Fix: refuse it always, or narrow section 7 through an ADR. | reproduced |
| 2 | `docker/check.sh:36` | `case` patterns in a here-document inside `$(...)`: macOS's bash 3.2 probably can't parse them, so `just check` would be red on a stock Mac (section 0). | not confirmed: `docker run --rm -v "$PWD/docker:/d:ro" bash:3.2 bash -n /d/check.sh` |
| 3 | `.claude/hooks/policy.toml:83` | `ruff.toml` and `pyrightconfig.json` are guardrails but missing from `[bash] protected` and `denyWrite`, so a shell command may change `tests/ruff.toml`. `.ruff.toml` is in no list. | read |
| 4 | `.claude/hooks/_lib.py:1026`, `:1042`, `:1070` | Since PR #28 a gained skip passes when the approved plan names the test: no ticket is needed, though section 23 asks for one, and naming the test as proof is enough. | read |
| 5 | `.claude/hooks/record.py:130` | A review is filed under the diff at hand-back, not the one reviewed. Code changed while a reviewer runs gets that reviewer's pass. | read |
| 6 | `.claude/hooks/commit_gate.py:158` | The gate takes the task from the commit message and never compares it with the active task, the branch or the records' `task`. | read |
| 7 | `.claude/hooks/bash_guard.py:39`, `:263` | For read-only agents a single `&`, `$(...)` and `git diff --output=` get past the allow-list, and the deny rules don't run for them. | read |
| 8 | `.claude/hooks/commit_gate.py:88` | `git commit -m ... <path>` commits only that path, not the diff that was verified and reviewed. `-o`, `-p` and `--pathspec-from-file` pass too. | read |

### Majors

| # | Where | Finding | Evidence |
| --- | --- | --- | --- |
| 9 | `framework_tests/test_workspace.py:137` | "The deleted plugin is still installed" can't fail: `find_spec` finds nothing once the folder is gone, even with the package still installed. The uninstall itself works. Fix: look for the distribution. | reproduced |
| 10 | `.claude/hooks/policy.toml:120`, `:128` | `git -C . push --force`, `reset --hard`, `apply` and a push to main get past the deny rules, which want the subcommand right after `git`. | read |
| 11 | `.claude/hooks/bash_guard.py:134` | A `cd` into a protected folder isn't followed, so a write after it isn't refused. | read |
| 12 | `.claude/hooks/record.py:219` | Since PR #28 the red run skips the old tests of a file but is stored as having seen them, so an assertion added to one later is accepted unseen. | read |
| 13 | `.claude/hooks/checks.py:266` | A red run in which every new test is skipped passes, and the green run accepts tests skipped in both. | read |
| 14 | `.claude/hooks/prompt_guard.py:45` | `approve P1-01, but not P1-02` approves both, if both plans are written. | read |
| 15 | `.claude/hooks/tests/test_settings.py:20` | No test fails if `record.py` is taken off PostToolUse(Edit, Write, MultiEdit) in settings.json. | read |

### New minors

Product code and tests:
- The CI history scan is the last step, so a red `just check` skips it (`check.yml:38`).
- `/secrets/` isn't in `.gitignore`; `just verify` pastes its argument unquoted (`justfile:106`).
- `Ocp-Apim-Subscription-Key` and `x-functions-key` aren't masked (`redaction.py:14`; at the latest in P1-11).
- A secret in a URL's query is accepted, and `repr(settings)` shows it (`settings.py:68`).
- `just report` calls `npx` through PowerShell, which a default Windows policy may refuse (`justfile:59`); not tried.
- `check-windows.yml:33` also leaves out `prek install` and the pyright install, which its comment doesn't say.
- The versions of uv, just and Gitleaks are repeated in workflows and tests, and no test compares them with their source.
- `pyproject.toml` and the justfile hold the GitHub-only workflow lint; nothing plans its move to `ci-github`.
- Tests: helpers are copied between files (`_just`, `_run`, `_output`, `project`, the planted key); `test_git_hooks.py:35` copies
  only `packages/`, so the first plugin probably breaks it; `test_static_checks.py:152` lints without `--force-exclude`;
  `test_logs.py:59` leaves the log record factory replaced; `test_runner_image.py:301` reads the person's git config;
  `test_kernel_rules.py:82` inherits `PYTEST_ADDOPTS`; `test_git_hooks.py:5` doesn't say that it needs uv's index cache;
  `test_builder_files.py:136` skips without a task id.
- No test covers: the httpx2 and boto3 bans, `env` from a secret store or an env file, the gate rule `maxFailures`, the last
  resort of `standard.py:20`, and the value of `duration_ms`.

Builder kit:
- `just verify` runs in fixed order on one process, as pytest-randomly and pytest-xdist aren't installed, and doesn't say so.
  CLAUDE.md, the justfile and P0-02's Log say "random". P1-12 adds both.
- Section 23 lacks hooks and rules added in this phase, and `permissions.ask` lacks the newer guardrail files.
- Patterns live in scripts instead of policy.toml; the config lint skips five regex keys; `max_rounds` is read by nothing;
  helpers are duplicated in the hooks and their tests.
- The phase-gate skill doesn't ask for the security-reviewer; the verifier has no Grep, though section 23 lists it.
- `sets_a_hook` misses `--remove-section prek`, interpreter code and `eval`, and refuses `--get`.
- `rm -rf .github` and other folders without a final slash get past `protected_write`; only docs/progress/tasks isn't in
  `denyWrite` too. A `$(...)` in a commit message can change the index after the gate looked.
- Changing only a test's docstring makes it a red target; nested test classes get a wrong node ID; a syntax error probably
  counts as red.

Docs:
- The "Blueprint change" texts of ADRs 0024 to 0027 were never applied, nor was the new skip rule. The person updates the
  live doc and runs `just blueprint-sync`, best before Phase 1, whose plans read sections 0, 5, 14 and 22.
- AGENTS.md: the gate by hand can't pass for a code change, as only hooks store its records; `just test <type>` takes a
  folder, which four of the types don't have.

### Open minors from the task Logs

Each was checked against the code. Fixed since: `UV_CACHE_DIR` in the workspace tests, the PT018 ignore, `py.typed`, the
`git commit -n` spellings, the end anchor of `verifier_allow`, the docstring of `checks.py full`.
- just (`claude-config.yml`) and pyright (`just setup`) are installed without a version.
- Git settings in environment variables can reach the history scan; no workflow sets any.
- pyright never reads `.claude/hooks`, as it skips folders whose names start with a dot (a copy elsewhere had 0 errors on
  2026-12-28).
- `BANNED_SDKS` misses `google.oauth2` and four `langchain_*` packages.
- `framework_tests/` has no TID251 bans; section 8 says more about `tests/ruff.toml` than section 22 puts there.
- `test_static_checks.py` proves only two ruff families, and neither basic mode nor strict for `plugins/`.
- The security ignores for `.claude/hooks` cover whole files.
- No test puts credentials in `api_url` or `openapi_url`; none reaches the plugin's own policy markers (P1-12).
- `record.exc_info` stays unmasked; a numeric placeholder with an argument that can't be printed gives a misleading error.
- allure-pytest writes exception texts and parameters unmasked (P1-11); Allure's report loads Google Analytics (P2-04).
- `config show` prints app and account names as they are; doctor's advice without uv on `PATH` could be clearer.
- `just test` and `just blueprint-sync` paste their arguments unquoted.
- Three tests need `.devcontainer/`, and workflow tests skip only without `.github/` (P8-01); a test repeats just's version (P2-11).
- The root project is `qa-template` where section 6 has `qa-platform`; a workspace test names a venv outside the repository.

## Proposals for Phase 1

For the person to decide; no task file was changed.

| Task | Proposed change |
| --- | --- |
| P1-01 | Add `justfile`, `pyproject.toml` and `uv.lock` to `files` (`just demo`, FastAPI and its server; `demo_app/` isn't a workspace member). Say that the tests go when `demo_app/` is deleted, and that the shop address in `local.toml` is a placeholder. |
| P1-02 | Add `packages/qakit/pyproject.toml`, `uv.lock`, `qakit/config/settings.py` (it has no timeouts) and `qakit/observability/**` (the trace context's home, section 5; today there is only a correlation ID per test). |
| P1-03 | Add `qakit/config/settings.py` for the strategy and certificate paths, and `packages/qakit/pyproject.toml` with `uv.lock` if the plan needs a library. |
| P1-04 | Add `packages/sut/pyproject.toml`, `pyproject.toml` and `uv.lock` (datamodel-code-generator, pydantic for `sut`). |
| P1-05 | Its checks need pytest-xdist and pytest-randomly, which P1-12 adds. Move both here, with P1-12's note on the run ID and worker, plus `pyproject.toml`, `packages/*/pyproject.toml` and `uv.lock`. `just verify` then runs in random order and in parallel, as it claims. |
| P1-06 | Add `packages/qakit/pyproject.toml`, `uv.lock` (dirty-equals, inline-snapshot) and `qakit/__init__.py` (the ban's message says `qakit.eventually()`). |
| P1-07 | Take the hook-sharing note from P0-13 (prek's registration in `.git/config` from git 2.54), as this task changes `just setup`. Decide where browser tests run: section 22 allows no browser in `framework_tests/`, and section 16 no browser download in CI, while `check.yml` runs `just setup` outside the image. Decide how `--base-url` reaches the settings (section 7). |
| P1-08 | It signs in with `secret://` passwords, but nothing resolves them until P3-03: bring the environment resolver forward. Add `qakit/pytest_plugin/**`, `demo_app/**` (the sign-in counter) and the package files if a file lock library is added. |
| P1-09 | Add a home for its checks, such as `framework_tests/sut/**`, and `packages/sut/pyproject.toml`. Own section 8's Semgrep rules (XPath, positions, hard-coded URLs), which no task has. |
| P1-10 | Say who starts the demo shop for `just test`, and which CI job runs `tests/`. Own the Allure labels of section 15 (epic, layer, owner, tag, `tms` and `issue` links), which no task has. |
| P1-11 | Same browser question as P1-07. Mask the two API-key headers above. |
| P1-12 | Keep timeouts, reruns, quarantine and loadgroup. Add `packages/qakit/pyproject.toml`, and the lock-file test that rejects `pytest-order` and `pytest-dependency` (sections 8 and 22), which no task has. |
| P1-13 | Add `pyproject.toml` and `uv.lock` (pytest-watcher). `just fix` exists since P0-11. The sandbox puts a placeholder at `.vscode`, so check first whether Claude can write there. |
| P1-14 | pytest-cov and mutmut must be installed by an earlier task, such as P1-12, with their tables in `pyproject.toml`. |

Later tasks: P2-06 (the workflow lint's move, the image's publishing, `pip-audit`, a strict probe for `plugins/`, `WORKSPACE` in
`test_git_hooks.py`), P2-11 (every place that repeats a version), P3-01 (a check for the secret-store layer), P3-08 (`just setup`
copies `.env.example`), P8-01 (`test_static_checks.py:110`, `test_git_hooks.py:455`, CODEOWNERS, the kit's entries in root
files, the root project's name).
