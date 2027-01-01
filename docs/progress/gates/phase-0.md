# Phase 0 exit gate

**Status: BLOCKED (fifth round, 2027-01-01).** Every check is green and the product passes, but in the builder kit 4 blockers
and 6 majors are open, judged by ADR 0028 as amended. Four of the nine findings of round 4 are closed (22, 11, 26, 27) and five are
open through other forms; five findings are new. Judged: main at 7c427c3. The first round (2026-12-30) read the phase's diff,
`1c41a6b..c9dfb87`; the second what changed up to 9d735fd (PRs #29, #30 and #31); the third the kit's changes up to 31dc341 (PRs #32
and #33); the fourth up to 3807b8f (PR #35, with ADR 0028); the fifth the kit's changes since (PR #37, which amends the ADR). The
product hasn't changed since round 2.

## Checks

| Check | Command | Result |
| --- | --- | --- |
| Tasks done | `python3 .claude/hooks/checks.py phase 0` | P0-01 to P0-12 and P0-14 done |
| `just check` in CI on main | `gh run view 53175380357` | green at 7c427c3 (workflow `check`, then the history scan) |
| Builder kit in CI | `gh run view 53175380291` | green at 7c427c3 (`claude-config`) |
| Windows in CI | `gh run view 53023566188` | green at 9d735fd (`check-windows`, by hand): 316 passed, 5 skipped. Not run at 7c427c3; since then only the kit, AGENTS.md, CLAUDE.md and docs changed |
| Runner image in CI | `gh run view 53021553210` | green at c03c5a3, with both scripts parsed by bash 3.2; nothing in its path filter changed since |
| `just check` three times | verifier, 2027-01-01, the bare recipe | exit 0, 0 and 0 at 7c427c3, as the task notifications gave them; each run 321 framework tests and 753 kit tests passed, none skipped. Each went to the background, and the verifier started the next after the last had finished. In each, the sandbox refused registry.npmjs.org, and no check failed |
| `qakit doctor` on a fresh clone | `git clone` from GitHub, then `uv run --directory <clone> qakit doctor` | exit 0 at 7c427c3, without `just setup`; uv's cache was warm |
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

Fifth round, `git diff 3807b8f origin/main -- .claude AGENTS.md CLAUDE.md docs/adr` (PR #37):

| Part | code-reviewer | pattern-reviewer | security-reviewer |
| --- | --- | --- | --- |
| The kit | changes requested: 2 blockers, 3 majors, 6 minors | changes requested: 1 blocker, 4 majors, 5 minors | changes requested: 3 blockers, 3 majors, 3 minors |

Every reviewer reported reading all of its part. Where reviewers rated one finding differently, the highest rating stands.
"Probed" means the main session gave the command or source to the kit's own functions (`bash_guard.check`, `parse_commit`,
`weakened`) and read the verdict; no probed command was run. From the third round on the reviewers only read, and the main session
probed the blockers and majors, each time against the new kit and the one of the round before. In the fifth round it also:
- had bash 5.3.9 and git 2.53.0 show their side, in scratch folders and with harmless stand-ins;
- read the gate as its `main()` does, where round 4 called `parse_commit` alone and so missed a step;
- compared the guard's reading with bash's on random input: 30,000 scripts, in which bash ran about 4,600 marked commands, and about
  14,000 accepted commands in each of the two certain forms;
- switched off single rules in a copy of the kit and ran the guard's 515 tests.

### Still open: 4 blockers and 6 majors

All are in the builder kit. "Regression" means that the kit at 3807b8f refused the command and the kit at 7c427c3 doesn't. The guard
results are for the hooks alone; where the sandbox still helps, the row says so. `⏎` stands for a new line.

| # | Severity | Where | Finding | Evidence |
| --- | --- | --- | --- | --- |
| 18 | blocker, partly a regression | `commit_gate.py:240`; `_lib.py:476` | Closed in the guard, open in the gate. The guard gives `commit_form` the raw command, but the gate's `main()` joins lines first, also inside the quoted heredoc of a message, where bash keeps them. So the two read different text. A subject wrapped with a backslash, `feat(calc): add \⏎numbers [P0-13]`, passes the gate as one line, while git's subject is `feat(calc): add \` without the task. With `EO\⏎F` in the body and `-a` after it, the gate reads an `-a` that git never gets, the effect of 24. In the guard the same joining is a regression: after `a="$(cat <<'EOF'⏎see \⏎EOF⏎)"`, every line up to the next heredoc counts as text, so `rm -rf docs` there passes. Fix: give the gate the raw command, and leave heredoc bodies in `"$(...)"` as they are. In the same change `commit_form` must join `\⏎` without ending the word, or `--a\⏎men` passes as `--a men`; today only the gate's joining stops that. | probed; bash's side run |
| 24 | blocker | `_lib.py:1096` | The one option reader knows no negated options, and git takes them. `-m 'feat: x [P0-13]' --no-message -m 'wip'` is committed as `wip`, while the gate checks the first. `-a --no-all` commits only what is staged, while the gate believes `-a` and no longer reports that the working tree it verified differs. Older than this diff. Fix: a list of the options a commit may have, and a refusal of every other, negated and shortened ones included. | probed; run in git |
| 7a | blocker | `bash_guard.py:986`; `policy.toml:125` | The words are judged right now, and the fuzzing found no command in the plain form that bash reads otherwise. But the kit judges options by program name, and Claude Code puts its own programs in front of some names: in its Bash tool `find` is bfs 4.1.1, which also deletes with `-rm`. `find packages/qakit/src -name steps.py -rm` passes, and the sandbox leaves that file writable. Older than this diff. The security-reviewer also named options of ugrep, which stands in for grep (`--filter`, `--save-config`): Claude Code's wrapper hands those to GNU grep, which refuses them, so that half doesn't hold. Fix: a list of the allowed options of `find`, as pytest has, rather than one of the refused ones. | probed; `-rm` run on a temp file |
| 23 | blocker | `_lib.py:220`, `:317`, `:621` | Every form of round 4 is closed. Three others still hide what follows, all older than this diff. (1) In `[[ $msg =~ (#[0-9]+) ]] && rm -rf docs`, which is ordinary shell, the `#` after `(` counts as a comment. (2) `$'...'` with an escaped quote, `echo $'can\'t fix #12'; cat .env.local`: the quote is taken to end there. `git commit -n` hides behind both, from the gate as well. (3) `shell_words` has a comment rule of its own, so the redirection in `echo $(date)#1 > tests/pytest.ini` isn't seen. The code-reviewer rates (1) and (2) a blocker, as 23 was in round 4; the pattern-reviewer rates (3) a major. Fix: read `$'...'` in every scanner, don't take `#` after `(` for a comment in `[[ ]]`, and use `comment_starts` in `shell_words`. | probed; bash's side run |
| 28 | major, regression | `_lib.py:347` | New, from the fix of 23. `_param_end` counts a plain `{` in `${...}` as nesting, where bash ends at the first unquoted `}`. After `name="${line%%{*}"`, an ordinary way to cut a string, everything up to the end is one command, so `cd packages; rm -rf qakit` after it passes. A path from the root is still seen. The sandbox covers the blueprint, the kit and each pyproject.toml, not the source under `packages/`. An older form with the same effect: `v="${v#'"'}"`. Fix: count only a nested `${`, and let single quotes quote there. | probed; bash's side run |
| 25 | major | `bash_guard.py:869`, `:872`, `:897` | The reported spellings are refused. But the check compares a variable's whole value with `git` or `commit`, so `GIT=$(command -v git); $GIT commit -n -m x`, `g=/usr/bin/git`, `c='commit -n'; git $c` and `cmd='git commit -n -m x'; $cmd` pass, though ADR 0028 says git through a variable is refused. A tab after `commit` and a newline before `git` pass the guard too; whether the gate's hook fires for them wasn't tried. Fix: refuse a program or git subcommand from a variable whose value isn't known, or whose first word is git or commit; want a plain space. | probed |
| 29 | major | `bash_guard.py:134` | New; older than this diff. A credential file is seen only as a word of its own. `rg -uuu API_KEY` and `rg --hidden --no-ignore API_KEY .` read `.env.local` without naming it, and `file -f.env.local` and `grep -f.env.local x README.md` name it inside an option. policy.toml says the sandbox doesn't enforce the `.env.*` pattern on Linux; that wasn't tried, and no such file exists here today. Fix: judge the text after a short option's letter, and refuse the options that make a search take ignored files. | guard probed |
| 30 | major | `test_words_as_bash_reads_them.py:147` | New. The assertion that the gate refuses the commits of 18 can't fail: their subject, `x [P1-01]`, is refused whatever the options are. The test before it calls `commit_form` on the raw text, which isn't what the gate gives it. That is why 18 in the gate stayed unseen. Fix: an accepted subject in the `ready` fixture, and each case of COMMITS through the guard and the gate. | read |
| 31 | major | `_lib.py:1019` | New. No test covers the rule on `~` in a commit, which the amended ADR promises. With the rule switched off, all 515 tests of the guard pass, and the gate's own tests hold no `~`. The rule itself works. | run in a copy |
| 32 | major | `_lib.py:763` | New; older than this diff. `argv` stops at the first unquoted `$(...)`, so later options aren't judged: `git reset $(git merge-base origin/main HEAD) --hard` passes, and so does `git push origin $(git branch --show-current) --delete`, though the person is asked about a push. Neither the sandbox nor CI stops a local reset. Fix: take a substitution as one unknown word and read on. | probed |

What they have in common:
- The commit form (18, 24, 25) needs no more shell. It needs one raw text for both hooks and a list of what is allowed, where the
  code still lists what is refused.
- The reviewers' form holds. What is left there (7a, 29) is about what the programs do with their options.
- For everyone else (23, 28, 32, and the guard's half of 18) the scanner again gained grammar and lost ground: two forms that the
  kit of round 4 refused pass now. This is the third round in a row in which a fix of the scanner opened something.

For the person to decide:
- whether 18, 24 and 25 are fixed as above, with a list of allowed commit options (that changes ADR 0028's text on the commit form);
- whether `find` gets a list of allowed options, or the reviewers lose it, as they have Glob and Grep;
- for the main session, whether the scanner is fixed once more (23, 28, 32), or ADR 0028 says that a command hidden behind syntax
  the scanner misreads is a minor when the sandbox, the ruleset, CI or the person's review stops what it does. The second would end
  the cycle; what is lost is a local `git reset --hard`, a read of `.env.local` and a deleted folder of product code that git can restore
  once it is committed;
- as in the earlier rounds, the fix comes as a kit patch that the person applies. None was made here.

### Findings of the fourth round

State after PR #37.

| # | Finding | State |
| --- | --- | --- |
| 7a | Read-only agents could run any program behind an allowed name | the reported forms are fixed; open through `find -rm` |
| 22 | Patterns became more words than the guard judged | fixed |
| 18 | A backslash in the commit's heredoc hid `-n` or a path | fixed in the guard; open in the gate |
| 23 | A `#` that is no comment hid the rest of the line | the reported forms are fixed; open through others, and the fix caused 28 |
| 24 | The gate read a commit's options with a loop of its own | fixed; open through negated options |
| 11 | A subshell's last word kept its `)` | fixed |
| 25 | A commit through a variable or odd spelling | quotes and spaces are fixed; other variable values are open |
| 26 | pytest's `@file` and `-- -pmodule` | fixed |
| 27 | No test proved the arithmetic reading | fixed: without it in `_split`, a test fails |

### Findings of the third round

State after PR #35, as round 4 judged it by ADR 0028; round 4's own findings are above. "Regression" here means against 9d735fd, and the lines are those of 31dc341.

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
`$(...)`; probed again), the size of a brace range, `_inline_heredocs`, and what the verifier is told about runs in a row. PR #37: commit
messages that hold `"round #3"` or `"a && b"`, a reviewer's `> /dev/null` and quoted `|`, options between `uv` and `add`, `bash --norc -c`,
`((ls); cd docs; ...)`, `gh run view --web` (all probed again), the gaps in ADR 0028's "Blueprint change", and CLAUDE.md on pyproject.toml.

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
- Fourth round, over-refusals (probed again): a commit message or a search that names `uv add` after a space; python code in a
  heredoc that only reads and names `.claude/hooks`.
- Fifth round, over-refusals that round 4's kit didn't have (probed): `echo "$((1 << 2))"` and any shift by a number in double quotes;
  `for ((i=1; i<=8; i<<=1))`; a quoted heredoc, a commit message's too, that mentions `` `cat <<EOF` `` in backquotes; a heredoc line such
  as `PYTHON = str(1)` under the delimiter `PY`, also outside `$(...)`, where bash ends nothing early; `tee /tmp/x <<EOF` with a
  `$(date)` in the text; the verifier's `gh run list -w check`, where `-w` is `--workflow`.
- Fifth round, over-refusals that round 4's kit had too (probed): a commit message whose last line ends in a backslash.
- Fifth round, still let through (probed; rare or written to evade): `rm -rf docs>/dev/null` and `(rm -rf docs)>/dev/null`, as the
  redirection sticks to the word; `(( a << b ))` and then a command split with a backslash, a regression; `bash -c -e '...'`; code piped
  from a heredoc to a shell on the line after its delimiter; `${ rm -rf docs; }`, which bash 5.3 runs (ADR 0028 speaks of 5.2, and this
  machine has 5.3.9); `echo $(case x in x) rm -rf docs;; esac)`; `(rm -rf docs)# it's`; `git commit ... --e`, short for `--edit`;
  `git commit ... > /tmp/x'-a'`, where bash takes `/tmp/x-a` for the file and the gate reads an `-a`.
- Fifth round: no test fails without the arithmetic and the `${...}` branches of `join_continuations` and `substitution_end`, the backquote
  half of `early_delimiter`, or pytest's `---` rule (each switched off in a copy).
- Fifth round: leftovers (read): `WORD_BREAK` is unused, `substitution_spans` has a backquote loop beside `backquote_end`, the pattern
  for a literal `git commit` stands in both hooks, and the second `@` check in `pytest_problem` can't be reached.
- Fourth round: the three patterns of PR #35 (`PLAIN_WORD`, `PLAIN_REDIRECT`, `_COMMIT_*`) are in scripts too, as below.
- `just verify` runs in fixed order on one process until P1-12 adds pytest-randomly and pytest-xdist; it says so now.
- Section 23 lacks hooks and rules added in this phase.
- Patterns live in scripts instead of policy.toml, and the third round's diff moved more there (`bash_guard.py:515`, `:857`); `max_rounds` is read by nothing; helpers are duplicated in the hooks and their
  tests.

Docs:
- The "Blueprint change" texts of ADRs 0024 to 0028 were never applied, nor was the new skip rule. The person updates the
  live doc and runs `just blueprint-sync`, best before Phase 1, whose plans read sections 0, 5, 14 and 22.
- ADR 0028's "Blueprint change" now names every place the pattern-reviewer found, but four edits don't fit: the row it places in the
  risk table stands in the table on where each rule is enforced, and the new text there would also cover `git push`, which is still
  asked; the new hooks-table row names only a heredoc that never closes; two edits change one sentence; and the Decision still says
  that every guardrail is in `denyWrite`, where only those that exist are.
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

For the person to decide; no Phase 1 task file was changed. Written in the first round; PRs #29 to #37 touch no Phase 1 task file.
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
