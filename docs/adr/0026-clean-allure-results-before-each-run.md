---
status: accepted            # proposed | accepted | superseded by NNNN
date: 2026-12-26
deciders: [BelakorGit]
---
# 0026 Each pytest run starts with an empty Allure results folder

## Context
§14 sets `--alluredir=reports/allure-results` for every run, and §15 uses `minTestsCount` to catch a run that collected
0 tests. allure-pytest adds its files to that folder and leaves the old ones there. So after one good run, a run that
collects nothing still has the earlier results beside it, the gate counts those, and the accident passes. Results of
deleted or renamed tests stay in the report the same way.

allure-pytest has an option for this, `--clean-alluredir`, which §14 doesn't list. Checked on 2026-12-26 with
allure-pytest 2.16.2: it empties the folder when pytest starts, but not with `--collect-only`.

## Options
- **`--clean-alluredir` in `addopts`.** Holds for `pytest`, the IDE and every recipe alike. Each run, also of a single
  test, replaces the results of the one before.
- **Clean in the `just` recipes only.** Running one test in the IDE keeps the last full run, but §14 wants plain pytest
  to work the same way, and there the gate would still count old results.
- **Leave §14 as it is.** Results add up until someone deletes the folder, and the gate can't be trusted locally. A CI
  machine that starts empty isn't affected.

## Decision
`addopts` in the root `pyproject.toml` gets `--clean-alluredir`. The results folder then always describes one run, which
is what the gate and the report assume.

## Consequences
- Easier: `just report` shows the last run and nothing else, and a run of 0 tests fails the gate.
- Harder: a rerun of only the failed tests (§14, selective reruns; §20, Run again) would delete the first run's results
  and could then fail `minTestsCount`. Such a rerun passes an `--alluredir` of its own, and the report is built from both
  folders, which `allure generate` accepts. P1-12 and P6-10 build those reruns.
- Shards aren't affected: each has its own machine, and a merge job collects their results (§15).
- History isn't affected: it is in `reports/history.jsonl`, outside the results folder.
- Watch: with xdist, a worker that restarts after a crash may empty the folder in the middle of a run. P1-12 checks this.

## Blueprint change
§14, the `pyproject.toml` excerpt. After the line `"--alluredir=reports/allure-results",` add:

> "--clean-alluredir",              # one run per results folder (ADR 0026)

§14, "Selective reruns". After "so a lane can rerun exactly the failed or impacted ones." add:

> A rerun writes to a results folder of its own (`--alluredir`), because each run empties its folder first, and the
> report is built from both.

§22, the list of decisions: add ADR 0026, "Each pytest run starts with an empty Allure results folder".
