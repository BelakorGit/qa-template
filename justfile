# Builder recipes for the template repository (blueprint section 23, Phase 0.0).
# Phase 0 adds the product recipes from section 14. The builder kit needs macOS, Linux or WSL2.
kit := ".claude/hooks"

# List the recipes
default:
    @just --list

# First run: Python environment, uv's package index cache (the framework tests run uv offline), Allure command line, Gitleaks, git hooks, pyright for check-fast and the LSP plugin, kit self-check
setup:
    uv sync
    uv lock --check --refresh
    npm ci --ignore-scripts
    uv run --no-sync python tools/gitleaks.py install
    uv run prek install --config .pre-commit-config.yaml
    uv tool install pyright
    python3 {{kit}}/checks.py config

# Build the Allure 3 report and open it until Ctrl+C; `just report build` only builds it and exits 1 if the quality gate fails
report mode="open":
    npx --no-install allure generate reports/allure-results --clean --host 127.0.0.1 {{ if mode == "open" { "--open" } else if mode == "build" { "" } else { error("use `just report` or `just report build`") } }}

# Format, lint and types on changed files, in seconds
check-fast:
    python3 {{kit}}/checks.py fast

# What CI runs
check: hooks-test
    python3 {{kit}}/checks.py config
    python3 {{kit}}/checks.py full

# Static checks, then the task's tests three times in random order; `just verify red` proves new tests fail first
verify mode="green":
    python3 {{kit}}/checks.py verify {{mode}}

# The builder kit's own tests, including the seeded bad changes
hooks-test:
    uv run pytest {{kit}}/tests -q -p no:cacheprovider

# Split an exported blueprint into docs/blueprint/ (a person runs this after the live doc changes)
blueprint-sync file:
    python3 {{kit}}/blueprint_sync.py {{file}}
