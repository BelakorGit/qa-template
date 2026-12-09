## 16. CI/CD pipelines and quality gates

Four lanes run by default (PR, main, nightly and housekeeping) and four more arrive with their modules; each lane has a time budget and an explicit gate. Every lane is defined once, as a run profile that two generic `just` recipes hand to `qakit`, so it behaves the same on whichever CI vendor you keep. Budgets below are design targets for the template, to be tuned per product.

| Lane | Default | Trigger | What runs | Budget | Gate |
| --- | --- | --- | --- | --- | --- |
| PR | On | Every push to a pull request | `just check`; smoke UI and API on the PR environment; with impact selection on, the tests that import changed framework code; accessibility on key pages; consumer contracts and pact publish when contracts are on; an AI triage note on new failures when AI is on | 15 min | All static checks green; smoke `maxFailures: 0` |
| Main | On | Merge to main | Full regression on Chromium, sharded 4 to 8 ways; provider verification when contracts are on | 30 min | No new failures; lane quality gate |
| Nightly | On | Schedule | Cross-browser and devices, full accessibility, quarantine lane, 10× repeat of new tests; visual, ZAP, fuzzing and a load baseline when those modules are on (resilience runs weekly) | 3 h | Trends reviewed daily; regressions filed after triage |
| Housekeeping | On | Weekly | Data janitor, artifact retention, Renovate PRs; the removal matrix in the template repository | – | Removal matrix must pass |
| Release | Opt-in | Release-candidate tag | `can-i-deploy`, stress or soak in an agreed window, security sign-off, QA pipeline summary report | Per release | Go/no-go evidence pack, decided by people |
| Security | With AI pentest | A monthly window and before each release; weekly for high-risk apps | AI pentest inside the scope file; findings replayed and queued for review | 2 h | No confirmed high or critical findings |
| On demand | With the QA Console | A run profile started from the QA Console | The profile's tests on the environment and browser the tester picked; trace and video always on, no reruns | Set by the profile | Every failure reviewed in the console |
| Synthetic | Opt-in | Every 15 min | `prod_safe` checks against production | 5 min | Alert after 2 consecutive failures |

**One plugin per vendor.** Each CI vendor is a plugin that holds the pipeline files its vendor reads and implements up to three small ports: `CiContext` (run metadata, report paths), `CiReporter` (native check, summary, pull request comment) and `CiTrigger` (start a lane remotely). A vendor plugin leaves out a port its vendor cannot serve. Nothing outside that plugin names a vendor, so you keep one and delete the other three (section 5).

| Vendor | The plugin keeps | Where the vendor reads pipelines | Cloud credentials | How results show up |
| --- | --- | --- | --- | --- |
| GitHub Actions | `plugins/ci-github/` + `.github/workflows/` | `.github/workflows/` only | OIDC through `id-token: write` | Check run, job summary, pull request comment |
| Azure DevOps | `plugins/ci-azure-devops/pipelines/*.yml` | Any path, chosen when the pipeline is created | Workload identity federation service connection | Pull request status, published test results, build summary |
| GitLab | `plugins/ci-gitlab/.gitlab-ci.yml` | Any path, set in the project's CI/CD configuration file setting | OIDC through `id_tokens` | Test report in the merge request, merge request note |
| Bitbucket | `plugins/ci-bitbucket/` + `bitbucket-pipelines.yml` | Repository root only | OIDC through `oidc: true` on a step | Code Insights report, pull request comment |

Each vendor's OIDC token is exchanged for short-lived cloud credentials, so no long-lived cloud key sits in CI settings.

**Lanes are defined once.** A lane is a run profile from `config/run-profiles/` (what runs) plus a trigger (the vendor YAML) and a gate (the Allure quality gate), so CI and the QA Console run the same reviewed files. Vendor YAML only triggers, shards and stores artifacts; everything else is a recipe that runs the same on a laptop:

```just
# justfile (excerpt): what every vendor calls; a lane is a run profile
ci-shard profile shard="1" of="1":
    uv run qakit ci prepare --profile {{profile}}            # run id, branch, PR and paths from CiContext
    -uv run qakit run {{profile}} --shard {{shard}}/{{of}}   # the profile's selection, split by duration, seeded

ci-report profile:
    uv run qakit report build --merge reports/shards         # one Allure 3 report from all shards
    uv run qakit ci publish --profile {{profile}}            # summary, native check, PR comment through CiReporter
    uv run qakit report gate --profile {{profile}}           # the quality-gate verdict sets the exit code
```

The leading `-` lets a shard with failing tests still hand its results to the report job; the gate decides the lane's outcome.

```yaml
# .github/workflows/main.yml (excerpt): GitHub schedules, shards and stores artifacts
on:
  push: { branches: [main] }
permissions:
  id-token: write                  # OIDC to Azure, AWS or GCP: no stored cloud keys
  contents: read
  checks: write                    # the plugin publishes the gate as a check run
jobs:
  shard:
    runs-on: ubuntu-latest
    container: ${{ vars.QA_RUNNER_IMAGE }}   # docker/Dockerfile: Playwright 1.65 + uv + just
    strategy:
      fail-fast: false
      matrix: { shard: [1, 2, 3, 4] }
    steps:
      - uses: actions/checkout@<pinned-sha>
        with: { persist-credentials: false }
      - run: just ci-shard regression ${{ matrix.shard }} 4
      - uses: actions/upload-artifact@<pinned-sha>
        if: always()
        with: { name: "shard-${{ matrix.shard }}", path: reports/allure-results }
  report:
    needs: shard
    if: always()
    runs-on: ubuntu-latest
    container: ${{ vars.QA_RUNNER_IMAGE }}
    steps:
      - uses: actions/checkout@<pinned-sha>
        with: { persist-credentials: false }
      - uses: actions/download-artifact@<pinned-sha>
        with: { path: reports/shards }
      - run: just ci-report regression
```

```yaml
# plugins/ci-azure-devops/pipelines/main.yml (excerpt): the same recipes in Azure syntax
trigger: [main]
variables:
  runnerImage: myregistry.azurecr.io/qa-runner:1.65.0   # built from docker/Dockerfile
jobs:
  - job: shard
    strategy: { parallel: 4 }
    pool: { vmImage: ubuntu-latest }
    container: ${{ variables.runnerImage }}
    steps:
      - script: just ci-shard regression $(System.JobPositionInPhase) $(System.TotalJobsInPhase)
      - publish: reports/allure-results
        artifact: shard-$(System.JobPositionInPhase)
        condition: always()
  # the report job downloads the shard-* artifacts and runs: just ci-report regression
```

**Mechanics**

- One image everywhere: `docker/Dockerfile` starts from the Playwright Python image at the pinned version and adds uv and just. Every vendor runs that image, so CI never downloads browsers and a vendor switch changes no tool versions.
- Lane logic lives in the run profiles and `qakit`; the two recipes only pass a profile and a shard. Moving to another vendor means one short file per lane in its syntax, inside its own plugin.
- Third-party actions, tasks and images are pinned by commit SHA or digest and bumped by Renovate, which works on all four hosts; Dependabot is built into GitHub only.
- Each workflow grants only the permissions it needs, as in the excerpt above, and `actions/checkout` runs with `persist-credentials: false`, so no Git token stays on disk for later steps. zizmor checks both on every pull request (section 22).
- A new push cancels the pull request's previous run: `concurrency` with `cancel-in-progress` on GitHub, interruptible jobs on GitLab, `autoCancel` on Azure DevOps pull request triggers. Main and nightly runs are never cancelled, so every merge gets a result.
- Artifacts: `allure-results` per shard, plus traces and videos for failures only, kept 14 days. Published reports keep their history.
- The plugin's `CiReporter` posts one pull request comment per run with the Allure summary, the quality-gate result and a collapsed AI triage note per failure, and updates it on each push.
- PR environments come from the product pipeline; the test lane waits on `qakit doctor --sut-only` before running.
- The QA Console can start a lane remotely: `CiTrigger` starts it with the run profile as a parameter (a `workflow_dispatch` event, an Azure Pipelines run, a GitLab pipeline trigger or a Bitbucket custom pipeline), and live results stream back through the console reporter.
