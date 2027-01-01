# Phase 0 exit gate

**Status: BLOCKED (fourth round, 2027-01-01).** Every check is green and the product passes, but in the builder kit 5 blockers
and 4 majors are open, judged by ADR 0028. Two of the blockers are at least partly regressions of the last fix. The person decides
how they are fixed. Judged: main at 3807b8f. The first round (2026-12-30) read the phase's diff, `1c41a6b..c9dfb87`; the second
what changed up to 9d735fd (PRs #29, #30 and #31); the third the kit's changes up to 31dc341 (PRs #32 and #33); the fourth the
kit's changes since (PR #35, with ADR 0028). The product hasn't changed since round 2.

## Checks

| Check | Command | Result |
| --- | --- | --- |
| Tasks done | `python3 .claude/hooks/checks.py phase 0` | P0-01 to P0-12 and P0-14 done |
| `just check` in CI on main | `gh run view 53075168947` | green at 3807b8f (workflow `check`, then the history scan) |
| Builder kit in CI | `gh run view 53075168917` | green at 3807b8f (`claude-config`) |
| Windows in CI | `gh run view 53023566188` | green at 9d735fd (`check-windows`, by hand): 316 passed, 5 skipped. Not run at 3807b8f; since then only the kit, AGENTS.md, CLAUDE.md and docs changed |
| Runner image in CI | `gh run view 53021553210` | green at c03c5a3, with both scripts parsed by bash 3.2; nothing in its path filter changed since |
| `just check` three times | verifier, 2027-01-01, the bare recipe | exit 0, 0 and 0 at 3807b8f; each run 321 framework tests and 642 kit tests passed, none skipped. The verifier reports that it ran them one after another; the first went to the background after 180 s and finished there. In each, the sandbox refused registry.npmjs.org, and no check failed |
| `qakit doctor` on a fresh clone | `git clone` from GitHub, then `uv run --directory <clone> qakit doctor` | exit 0 at 3807b8f, without `just setup`; uv's cache was warm |
| Kernel coverage, mutmut | not run | the skill starts them at phase 1, and pytest-cov and mutmut aren't installed |
| Removal matrix | not run | starts at phase 3 |
| Superseded run cancelled | not shown | #25 and #27 were closed and new pull requests opened, so no two runs shared a group; tests pin the settings |

## Whole-phase review

`record.py` keeps one record per reviewer and diff, so these tables are the only place with every verdict.

First round, `1c41a6b..c9dfb87`:

| Part | code-reviewer | pattern-reviewer | security-reviewer |
| --- | --- | --- | --- |
| A: `packages/`, `config/` | changes requested: 1 blocker, 1 minor | changes requested: 1 blocker, 1 minor | pass, 2 minors |
| B1: tests of docker, git_hooks, ci, recipes | pass, 4 minors | pass, 5 minors | – |
| B2: the other framework tests | changes requested: 1 major, 5 minors | pass, 6 minors | – |
| C: `.claude/`, `CLAUDE.md` | changes requested: 2 blockers, 7 majors, 5 minors | changes requested: 2 blockers, 11 minors | changes requested: 5 blockers, 2 majors, 1 minor |
| D: CI, `justfile`, `tools/`, `docker/`, root | changes requested: 1 blocker, 3 minors | pass, 4 minors | pass, 3 minors |
| E: `docs/`, `AGENTS.md` | pass, 9 minors | pass, 6 minors | – |

Second round, `c9dfb87..9d735fd`:

| Part | code-reviewer | pattern-reviewer | security-reviewer |
| --- | --- | --- | --- |
| `.claude/` (PRs #29 and #31) | changes requested: 1 blocker, 3 majors, 6 minors | changes requested: 1 blocker, 4 minors | changes requested: 1 blocker, 3 majors, 4 minors |
| Everything else (mostly PR #30) | pass, 1 minor | pass, 3 minors | pass |

Third round, `git diff 9d735fd origin/main -- .claude AGENTS.md docs/progress/tasks/P0-14.md` (PRs #32 and #33):

| Part | code-reviewer | pattern-reviewer | security-reviewer |
| --- | --- | --- | --- |
| The kit | changes requested: 3 blockers, 3 majors, 7 minors | changes requested: 1 blocker, 2 majors, 7 minors | changes requested: 3 blockers, 4 majors, 2 minors |

Fourth round, `git diff 31dc341 origin/main -- .claude AGENTS.md CLAUDE.md docs/adr` (PR #35):

| Part | code-reviewer | pattern-reviewer | security-reviewer |
| --- | --- | --- | --- |
| The kit | changes requested: 4 blockers, 2 majors, 4 minors | changes requested: 3 blockers, 1 major, 5 minors | changes requested: 4 blockers, 2 majors, 5 minors |

Every reviewer reported reading all of its part. Where reviewers rated one finding differently, the highest rating stands.
"Probed" means the main session gave the command or source to the kit's own functions (`bash_guard.check`, `parse_commit`,
`weakened`) and read the verdict; no probed command was run. In the third and fourth rounds the reviewers only read, and the main
session probed the blockers and majors: in the third against the kit at 31dc341 and at 9d735fd, in the fourth at 3807b8f and at
31dc341. In the fourth it also had bash print the words it makes of the quotes, heredocs and patterns below.

### Still open: 5 blockers and 4 majors

All are in the builder kit, and judged by ADR 0028. "Regression" means that the kit at 31dc341 refused the command and the kit at
3807b8f doesn't; the others are older than PR #35. The guard results are for `bash_guard.py` alone; where the sandbox still helps,
the row says so. `⏎` stands for a new line.

| # | Severity | Where | Finding | Evidence |
| --- | --- | --- | --- | --- |
| 7a | blocker | `bash_guard.py:913`, `:941`; `policy.toml:108`, `:114` | Read-only agents can still run any program. The allow-lists match the command's raw text, and their `\b` also matches before a quote or `=`, so an allowed name can begin something else. `ls=1 rm -rf packages/qakit/src` is an assignment and then `rm`. `git diff'tool' -y -x '<command>'` is `git difftool`, which runs the command; `diff''3` and `wc'url'` work the same way. Both lists have the gap. The sandbox leaves product code and tests writable. Fix: compare the program's and git's subcommand's whole unquoted words with the list, and refuse an assignment. | probed |
| 22 | blocker | `bash_guard.py:905`, `:952` | `plain()` allows a pattern after other text, so the words the guard judges aren't the words the program gets, which ADR 0028 promises. `uniq packages/qakit/src/qakit/reporting/*.py` matches two files, and uniq overwrites the second, steps.py; `uniq docs/adr/002[45]*` overwrites ADR 0025. A reviewer could write this by accident. `cat .e*` passes the check for credential files. `find pkg -d*` and `sort ''*` pass too, and need a file with a fitting name. Fix: refuse every unquoted `*`, `?` and `[` for these agents; the ADR's wording and the test that allows `ls pkg/*.py` change with it. | probed |
| 18 | blocker, partly a regression | `_lib.py:774`; `commit_gate.py:293` | The unquoted `$(cat ...)` of round 3 is refused. But `commit_form` joins lines that end in a backslash before it reads the heredoc, where bash keeps them. A body line that ends in a backslash just before `EOF` hides the delimiter, and `-n` or a path after the message passes the guard and the gate (a regression). `EO\⏎F` ends the message too early, so the same happens and the subject the gate checks isn't the one git gets (older). Fix: read the raw command, and take heredoc lines as they are. | probed |
| 23 | blocker, regression | `_lib.py:212`, `:339` | From the fix of 19. The scanner takes a `#` for a comment where bash doesn't, and drops the rest of the line from every check. It happens in nested quotes, `n="$(grep -c "finding #5" notes.md)"; rm -rf docs`, which is ordinary shell; after a substitution, `echo $(date)#1; cat .env.local`; and after `a\ #b`, in `${x/ #/_}` and in backquotes. `git push --force` hides the same way where the regular expressions don't see it, and so does `git commit -n`, which the gate doesn't see either. policy.toml says the sandbox doesn't enforce the `.env.*` pattern on Linux. The code-reviewer rates this a blocker, the pattern-reviewer a major. Fix: skip nested quotes with `double_quote_end`, and take `#` for a comment only where no word has begun. | probed |
| 24 | blocker | `commit_gate.py:114` | The guard and the gate share the words of a commit but read its options with two loops, and the gate's doesn't skip the value of `--trailer`, `--author`, `--date` or `--cleanup`. After `--trailer -a` it believes that `-a` was given, and no longer reports staged content that differs from the working tree it verified. After `--trailer '-mfix: x [P0-13]' -m 'wip'` it checks the trailer as the subject. Fix: read the options once, in `_lib.py`, for both. | probed; that git takes `-a` as the trailer's value was not run |
| 11 | major | `bash_guard.py:631` | The function and redirection forms of round 3 are fixed. In a subshell the last word keeps its `)`, so `(cd packages && rm -rf qakit)` and `(rm -rf docs)` pass, an ordinary form. The sandbox covers the blueprint, the kit and each pyproject.toml, but not the source under `packages/`. | probed |
| 25 | major | `bash_guard.py:847`; `settings.json:40` | Two kinds of commit that the gate may not see. `c=commit; git $c -n -m x` and `g=git; $g commit -n -m x` are no commit to the guard or the gate. `'git' commit`, `git 'commit'` and `git  commit` with two spaces pass the guard, while the gate runs only under `if: Bash(git commit *)`. Claude Code's docs call that filter best-effort and don't say whether it ignores quotes and spaces. The code-reviewer rates the variable a minor, as it is written to evade. Fix: put variables into the subcommand, and want the literal text `git commit` at the start. | guard probed; whether the hook fires wasn't tried |
| 26 | major | `bash_guard.py:1027` | A reviewer's `uv run pytest --collect-only` may carry `-k @file` or `-- @file`, which bring in options from a file, and `-- -pmodule`, which imports a module. The file or module has to exist already. Fix: refuse every word that starts with `@`, and after `--` every word that starts with `-`. | guard probed; pytest's side read |
| 27 | major | `test_bash_guard.py:173`, `:175`, `:276` | No test proves the arithmetic half of 19. With the three `_arithmetic_end` branches turned off in a copy, all 406 tests of the guard and of git commands still pass: the refused cases are caught by the rule on unclosed heredocs, and the allowed ones use `<< 1`, which was never taken for a heredoc. Fix: allow `echo $((1<<x)); ls`, and refuse a case whose delimiter does come. | run in a copy |

What they have in common: the guard still reads the same text in two ways. For the read-only agents, 7a and 22 are where the plain
form lets through more than the old checks behind it understand; for `git commit`, 18, 24 and 25 are where the one form is read
after another step or by a second parser. Both can be closed by narrowing the form, without teaching the scanner more shell. 23 is
different: the scanner for everyone else learned more grammar and lost ground. ADR 0028 doesn't ask it to be complete, but a
missed ordinary command counts.

For the person to decide:
- whether 7a, 22, 18, 24 and 25 are fixed by narrowing the two forms, with the change to ADR 0028's text that 22 needs;
- whether 23 is fixed in the scanner, or the comment rule is narrowed to a `#` at the start of a line or after a plain space
  outside any quote, substitution or `${...}`;
- as in the earlier rounds, the fix comes as a kit patch that the person applies. None was made here.

### Findings of the third round

State after PR #35, judged by ADR 0028. "Regression" here means against 9d735fd, and the lines are those of 31dc341.

| # | State |
| --- | --- |
| 18 | the reported form is fixed; open through another |
| 7a | the reported spellings are fixed; open through others, and as 22 |
| 19 | the reported forms are fixed; the fix caused 23, and half of it has no proving test (27) |
| 20 | fixed |
| 10 | fixed |
| 11 | the reported forms are fixed; a subshell is open |
| 16 | closed by the sandbox, whose `denyWrite` now holds the three pyproject.toml files (checked: they are read-only in this session). `sed "-i"`, `sort -o` and the other spellings still pass the guard |
| 21 | fixed |

As reported in the third round:

| # | Severity | Where | Finding | Evidence |
| --- | --- | --- | --- | --- |
| 18 | blocker, regression | `_lib.py:212`, `:523`; `commit_gate.py:87`; `bash_guard.py:807` | From the fix of 17. An unquoted `$(cat <<'EOF' ...)` after the message of a `git commit` hides what it prints, and every word after it. `-n` or a path there passes the guard, and the gate's parser reports no problem, so the pre-commit hook can be skipped or unreviewed content committed. The parser misses `--amend` too, but the guard refuses that one. Fix: refuse any substitution outside double quotes in a `git commit`, in both places. | probed |
| 7a | blocker, partly a regression | `bash_guard.py:860`, `:894`; `_lib.py:148` | The spellings of round 2 are refused, but read-only agents can still write files. (1) An apostrophe in a comment: `ls # don't ⏎ sort -o pkg/calc.py README.md`; the same with `git diff --output=` is also a regression, as this diff took both patterns out of `policy.toml:122`. (2) `ls # <<EOF ⏎ echo x 1> pkg/calc.py`. (3) `$'...'`, such as `find pkg $'-delete'`. (4) Braces, such as `sort {-o,pkg/calc.py} pkg/calc.py`. (5) Variables, such as `-del${X}ete` or `${o:=-delete}`. The sandbox leaves product code and tests writable. Fix: for these agents, refuse `$` outside single quotes, `$'...'` and brace expansion, and skip comments. | probed |
| 19 | blocker | `_lib.py:185`, `:207`, `:428` | New; older than this diff. `split_shell` knows neither comments nor arithmetic. After `ls # <<x` or `echo $((1<<x))`, the guard takes every later line for a heredoc's text: `git push --force`, `cat .env.local` and `rm pyproject.toml` pass there, and so does `git commit --no-verify`, which the commit gate doesn't see either. An apostrophe in a comment hides a later `cd` (`# don't ⏎ cd packages ⏎ rm -rf qakit`) or `$(...)` (what is left of 7b and part of 11). Fix: skip comments and read `$((...))` in every scanner. | probed |
| 20 | major, regression | `bash_guard.py:142` | From the fix of 16. `eval` anywhere in the words wins over a shell's `-c`: `bash -c 'echo x > pyproject.toml' eval` and `bash -c 'git -C . push --force' eval` pass. Fix: take `eval` only where a command starts, and judge both codes. | probed |
| 10 | major | `bash_guard.py:719`, `:755`, `:761` | The spellings of round 2 are refused. Shorter prefixes pass: `git push --m` (`--mirror`), `git push --b` (`--branches`), `git checkout --f`, `git restore --staged --w .`. So does a target in a variable: `b=main; git push origin "HEAD:$b"`. The person is still asked about `git push`. | probed; that git takes the prefixes was read, not run |
| 11 | major | `bash_guard.py:260` | A `cd` after `then`, `do` or `command`, or in `$(...)`, is followed now. One in `f(){ cd packages; rm -rf qakit; }; f` or after a redirection, `>/dev/null cd docs; rm -rf blueprint`, isn't. The sandbox's `denyWrite` covers the kit's folders and the blueprint, but not `packages/`. | probed |
| 16 | major | `policy.toml:91`; `bash_guard.py:591`, `:616`, `:888` | The commands of round 2 are refused, but others still write pyproject.toml, which defines green and which `denyWrite` leaves out: `sed "-i"`, `sort -o`, `git diff --output=`, `find . -name pyproject.toml "-delete"`, `eval "$x"`, `r=rm; $r pyproject.toml`, `files="uv.lock pyproject.toml"; rm $files`, and a sed script with `;` and the file in a variable. | probed |
| 21 | major | `bash_guard.py:299`, `:393` | New. A variable that nothing visibly sets isn't treated as unknown: `: "${f:=pyproject.toml}"; echo x > "$f"` and `rm -rf docs$unset` pass. | probed |

18, 7a, 19 and 20, and much of 16, have one cause: the guard reads shell text with its own scanner, which misses parts of the
shell's grammar, and each round found others. Adding the spellings above one by one would probably leave more for a fourth round.
The person decided on 2026-12-31:
- for the reviewers, the verifier and `git commit`, the guard refuses what it can't read for certain;
- everywhere else it catches mistakes, and the boundary is the sandbox (with pyproject.toml added to `denyWrite`), the ruleset on
  main, CI and the person's merge;
- 19 is fixed either way. The kit fix comes as a patch that the person applies, with an ADR.

### Findings of the second round

| # | Severity | Finding | State |
| --- | --- | --- | --- |
| 7a | blocker | Read-only agents could still write files | partly fixed, PRs #32 and #33; open |
| 7b | major | `substitutions()` knew no comments or quotes | fixed for read-only agents; for the others its rest went into 19, and is open as 23 |
| 4 | major | The tickets of one scope were pooled | fixed: each skip keeps its own (`_lib.py:1104`, `:1278`) |
| 10 | major | `--branches`, `*` refspecs, `HEAD:heads/main`, `clean -enotes` | fixed, PRs #32, #33 and #35 |
| 11 | major | A `cd` after `then`, `do` or `command`, or in `$(...)` | these are fixed; other forms are open |
| 16 | major | `eval`, `sed -Ei` and `sed --in-place` on pyproject.toml | these are fixed, and the sandbox stops the rest since PR #35; it caused 20 |
| 17 | major | The gate took `2>&1` for a path | fixed; it caused 18 |

### Findings of the first round

| # | Severity | Finding | State |
| --- | --- | --- | --- |
| 1 | blocker | `env` in TOML or a secret store was ignored when something else chose the environment | fixed, PR #30 |
| 2 | blocker | `docker/check.sh` didn't parse in macOS's bash 3.2 | fixed, PR #30; proven by run 53021553210 |
| 3 | blocker | `ruff.toml`, `.ruff.toml` and `pyrightconfig.json` weren't protected from the shell | fixed, PR #29 |
| 4 | blocker | A gained skip passed without a ticket | fixed, PRs #29, #32 and #33 |
| 5 | blocker | A review was filed under the diff at hand-back | fixed, PR #29 |
| 6 | blocker | The gate didn't compare the commit's task with the active one | fixed, PR #29 |
| 7 | blocker | `&`, `$(...)` and `--output` got past the read-only list | partly fixed, PR #29; the rest is open as 7a, 22 and 23 |
| 8 | blocker | `git commit -m ... <path>` committed other content than was verified | fixed, PR #29; it caused 17, and the fix of 17 reopened it as 18 |
| 9 | major | "The deleted plugin is still installed" couldn't fail | fixed, PR #30 |
| 10 | major | Options before the subcommand hid a forced push, `reset --hard` or `apply` | fixed, PRs #29, #32, #33 and #35 |
| 11 | major | A `cd` into a protected folder wasn't followed | partly fixed, PR #29; open |
| 12 | major | The red run counted old tests that it had skipped as seen | fixed, PR #29 |
| 13 | major | A red run in which every new test was skipped passed | fixed, PR #29 |
| 14 | major | `approve P1-01, but not P1-02` approved both | fixed, PR #29 |
| 15 | major | No test noticed `record.py` missing from PostToolUse(Edit, Write, MultiEdit) | fixed, PR #29 |
| – | – | The verifier lost the exit codes of `just check` | fixed, PRs #29 and #31 |

### Open minors from the reviews

Fixed since the first round. PR #30: the history scan after a red `just check`, `/secrets/` in `.gitignore`, a test for `env` from
a secret store. PR #29: the quoted arguments of `just verify` and `just blueprint-sync`, what `just verify` says about its order,
`permissions.ask`, the config lint's regex keys, the security-reviewer in the phase-gate skill, the verifier's Grep, `sets_a_hook`
as listed, folders without a final slash, docs/progress/tasks in `denyWrite`, docstrings, nested classes and syntax errors in the
red run, and AGENTS.md on the gate by hand. PRs #32 and #33: a parent of a protected folder (`rm -rf docs`), the bare `*`, the commit
message with `1)` before backquotes, the docstring of `commit_gate.py`, the gate by hand on a `task/<id>` branch and its wording in
AGENTS.md, the verifier's turns (24 now), and P0-14's Log, which names the run that proved blocker 2's fix. PR #35: the commands that
the third round still let through (`git clean -e -n`, `git reset $f`, `find` without a folder, `git restore --work`, the fourth nested
`$(...)`; probed again), the size of a brace range, `_inline_heredocs`, and what the verifier is told about runs in a row.

Product code and tests:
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
  `test_builder_files.py:136` skips without a task id. (Line numbers of the first round.)
- No test covers: the httpx2 and boto3 bans, the gate rule `maxFailures`, the last resort of `standard.py:20`, and the value
  of `duration_ms`.

Builder kit:
- From the person: bash_guard doesn't refuse `git stash` of a protected path (probed again). Only the sandbox's `denyWrite` stops
  it, which covers pyproject.toml since PR #35.
- From the person: the sandbox refused registry.npmjs.org during `just check`, but no check failed.
- Second round: `git config --edit` can change a hook with an editor set to a script (`sets_a_hook`, `_lib.py:641`; probed without the editor).
- Second round: a new test file's helpers can be emptied after the red run unseen (`record.py:251`; read).
- Second round: two skips the plan accepts are refused: one added after the red run to a test it left out, and a `<module>` skip in the
  red run (`_lib.py:1228`, `checks.py:223`; read).
- Second round: a reviewer resumed after it finished gets a new start marker, though the docstring says it keeps the first diff
  (`record.py:222`; read).
- Second round: `checks.py records` counts skipped tests as failed (`checks.py:566`; read).
- Second round: no test covers a verify run filed under another task (`commit_gate.py:216`), a missing VERIFY-RESULT line or tests
  changed during a run (`record.py:280`, `:291`).
- Third round, over-refusals: `sed -i 's/a$1/b/' notes.txt` (probed again); a newly accepted skip beside an older one with another
  ticket or none (`_lib.py:1281`; read).
- Third round: no test covers a bare module-level `pytestmark` beside an accepted `<module>` skip, the case reported as 4.
- Fourth round, over-refusals (probed): a commit in the promised heredoc form whose body holds `"round #3"` or `"a && b"`; a commit
  message or a search that names `uv add` after a space (`policy.toml:192`); a reviewer's `> /dev/null`, which ADR 0028 and the
  guard's own message allow, while `2>/dev/null` passes (`policy.toml:122`); a reviewer's quoted `|`, as in `grep 'foo|bar'` (older).
- Fourth round, over-refusal: python code in a heredoc that only reads and names `.claude/hooks` (met while probing).
- Fourth round, still let through (probed): options between `uv` and `add`, which matters for a plugin's pyproject.toml, as the
  sandbox leaves it out; `bash --norc -c '...'`, whose `--norc` is taken for `-c` (`bash_guard.py:156`); nested subshells written
  `((ls); cd docs; rm -rf blueprint; ls)`, read as arithmetic, a regression (`_lib.py:216`); the verifier's `gh run view --web`.
- Fourth round: ADR 0028 and the guard's message say that a commit holds nothing but `-m` and its text, while other options and
  redirections to outside the repository are taken and tested; no caller uses the redirections that `commit_form` returns (read).
- Fourth round: with `plain()` in front, older checks for read-only agents can't be reached (`bash_guard.py:915`, `:925`), and the
  comment at `policy.toml:117` still describes them as the working ones (read).
- Fourth round: the new tests repeat the third round's spellings and don't test the plain form as a rule (read).
- Fourth round: the three patterns of PR #35 (`PLAIN_WORD`, `PLAIN_REDIRECT`, `_COMMIT_*`) are in scripts too, as below.
- `just verify` runs in fixed order on one process until P1-12 adds pytest-randomly and pytest-xdist; it says so now.
- Section 23 lacks hooks and rules added in this phase.
- Patterns live in scripts instead of policy.toml, and the third round's diff moved more there (`bash_guard.py:515`, `:857`); `max_rounds` is read by nothing; helpers are duplicated in the hooks and their
  tests.

Docs:
- The "Blueprint change" texts of ADRs 0024 to 0028 were never applied, nor was the new skip rule. The person updates the
  live doc and runs `just blueprint-sync`, best before Phase 1, whose plans read sections 0, 5, 14 and 22.
- ADR 0028's "Blueprint change" misses places in section 23: the CLAUDE.md sample on `uv add`, the ask rules on `uv add` and
  `uv remove`, which can't fire now that the guard refuses both, and the line that offers the devcontainer as a way out of an
  unsandboxed Windows. It also says that every guardrail is in `denyWrite`, where files that don't exist are left out.
- CLAUDE.md says the sandbox keeps every pyproject.toml read-only. It is the root's and each core package's, not a plugin's.
- AGENTS.md: `just test <type>` takes a folder, which four of the types don't have.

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
- `just test` pastes its arguments unquoted in its Windows variant (`justfile:46`).
- Three tests need `.devcontainer/`, and workflow tests skip only without `.github/` (P8-01); a test repeats just's version (P2-11).
- The root project is `qa-template` where section 6 has `qa-platform`; a workspace test names a venv outside the repository.

## Proposals for Phase 1

For the person to decide; no Phase 1 task file was changed. Written in the first round; PRs #29 to #35 touch no Phase 1 task file.
Since ADR 0028 a person runs `uv add`, so each task below that adds a library needs the person at that step; its plan should list the
exact commands.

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
