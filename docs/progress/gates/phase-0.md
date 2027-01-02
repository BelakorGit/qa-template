# Phase 0 exit gate

**Status: BLOCKED (ninth round, 2027-01-02).** Every check is green and the product passes, but in the builder kit 7 blockers and 5 majors
are open, judged by ADR 0028 as amended a fifth time. Of round 8's twelve findings, 48, 54, 55 and 57 to 62 are closed as reported; 46, 51
and 56 are open through other forms. Seven of the twelve open findings are regressions of this patch. Judged: main at ab225e8. The first
round (2026-12-30) read the phase's diff, `1c41a6b..c9dfb87`; the second what changed up to 9d735fd (PRs #29, #30 and #31); the third the
kit's changes up to 31dc341 (PRs #32 and #33); the fourth up to 3807b8f (PR #35, with ADR 0028); the fifth up to 7c427c3 (PR #37); the
sixth up to fdd3ebe (PR #39); the seventh up to 5fcc43a (PR #41); the eighth up to 142180c (PR #43); the ninth the kit's changes since (PR
#45). The product hasn't changed since round 2.

## Checks

| Check | Command | Result |
| --- | --- | --- |
| Tasks done | `python3 .claude/hooks/checks.py phase 0` | P0-01 to P0-12 and P0-14 done |
| `just check` in CI on main | `gh run view 53293494612` | green at ab225e8 (workflow `check`, then the history scan) |
| Builder kit in CI | `gh run view 53293494617` | green at ab225e8 (`claude-config`) |
| Windows in CI | `gh run view 53023566188` | green at 9d735fd (`check-windows`, by hand): 316 passed, 5 skipped. Not run at ab225e8; since then only the kit, AGENTS.md, CLAUDE.md and docs changed |
| Runner image in CI | `gh run view 53021553210` | green at c03c5a3, with both scripts parsed by bash 3.2; nothing in its path filter changed since |
| `just check` three times | verifier, 2027-01-02, the bare recipe, one at a time | exit 0, 0 and 0 at ab225e8, by its report; each run 321 framework tests and 1,004 kit tests passed, none failed or skipped, and none overlapped another. It first handed back while run 1 was still going; the main session had it finish that run and make the other two. In each, the sandbox refused registry.npmjs.org, and no check failed |
| `qakit doctor` on a fresh clone | `git clone` from GitHub, then `uv run --directory <clone> qakit doctor` | exit 0 at ab225e8, without `just setup`; uv's cache was warm |
| What the sandbox hides (for 29), sixth round | `rg -uuu -l --max-depth 2 QA_PROBE_MARKER .`, once, in the main session | lists neither `secrets/probe.txt` nor `.env.probe`. `.env.probe` gave "Permission denied": the sandbox puts a null device in its place. ADR 0028 expected it to be listed |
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

Sixth round, `git diff 7c427c3 origin/main -- .claude AGENTS.md CLAUDE.md docs/adr` (PR #39):

| Part | code-reviewer | pattern-reviewer | security-reviewer |
| --- | --- | --- | --- |
| The kit | changes requested: 4 blockers, 6 majors, 6 minors | changes requested: 3 blockers, 5 majors, 6 minors | changes requested: 4 blockers, 7 majors, 5 minors |

Seventh round, `git diff fdd3ebe origin/main -- .claude docs/adr` (PR #41):

| Part | code-reviewer | pattern-reviewer | security-reviewer |
| --- | --- | --- | --- |
| The kit | changes requested: 6 blockers, 2 majors, 9 minors | changes requested: 2 blockers, 10 majors, 9 minors | changes requested: 6 blockers, 5 majors, 5 minors |

Eighth round, `git diff 5fcc43a origin/main -- .claude docs/adr` (PR #43):

| Part | code-reviewer | pattern-reviewer | security-reviewer |
| --- | --- | --- | --- |
| The kit | changes requested: 2 blockers, 8 majors, 7 minors | changes requested: 2 blockers, 3 majors, 7 minors | changes requested: 5 blockers, 4 majors, 4 minors |

Ninth round, `git diff 142180c origin/main -- .claude docs/adr` (PR #45):

| Part | code-reviewer | pattern-reviewer | security-reviewer |
| --- | --- | --- | --- |
| The kit | changes requested: 6 blockers, 3 majors, 8 minors | changes requested: 5 blockers, 3 majors, 6 minors | changes requested: 6 blockers, 4 majors, 2 minors |

Every reviewer reported reading all of its part. Where reviewers rated one finding differently, the highest rating stands.
"Probed" means the main session gave the command or source to the kit's own functions (`bash_guard.check`, `parse_commit`,
`weakened`) and read the verdict; no probed command was run. From the third round on the reviewers only read, and the main session
probed the blockers and majors, each time against the new kit and the one of the round before. In the sixth round it also:
- had bash 5.3.9, git 2.53.0, gh and python show their side with harmless stand-ins. The guard refused a real commit in a scratch
  repository, so what git commits for 33 follows from the words it gets and wasn't run;
- read the gate as its `main()` does;
- compared the guard's reading with bash's on random input: about 8,800 accepted commands in the reviewers' form (no difference), about
  19,300 in the commit form (it showed 33 and 36; 34 came from the reviewers), and 30,000 scripts, in which no miss was one that
  round 5's kit refused (40 came from the reviewers);
- gave both kits the 4,029 different Bash commands that this project's sessions have used: 26 that passed before are refused now
  by the check for hidden programs. 18 of them name their program (37, 38), 6 run one from a variable, which the ADR means to refuse,
  and 2 weren't sorted.

In the seventh round it did the same again, with both kits in clones:
- bash 5.3.9 ran 24 of the forms below with a stand-in `git` that only prints its words: git gets `commit -n` in 23, and in the
  last `git-commit` gets `-n`;
- about 8,800 accepted commands in the reviewers' form and 14,300 in the commit form showed no difference from bash. Of the random
  scripts that the new kit lets through, fdd3ebe's kit refused only some, each with its hidden-program message;
- of the 4,117 different Bash commands that this project's sessions have used, none is newly refused, 28 pass again, and the check for
  hidden programs refuses none;
- the new tests ran on fdd3ebe's kit: of the 76 new cases 58 fail there and 18 pass. Of the 18, 11 are commands that must
  keep passing, and 7 are refusals that the old kit had too;
- 15 of the new rules were taken out of a copy one at a time, and four of the kit's test files run each time: 9 were noticed, 6 weren't
  (53 and the seventh round's minors).

In the eighth round it did the same, against 5fcc43a's kit:
- about 4,060 accepted commands in the reviewers' form and 6,290 in the commit form showed no difference from bash. Of about 3,370 random
  scripts that ran, 66 differed, and 5fcc43a's kit let all of those through too;
- of 4,227 different Bash commands of this project's sessions (this round's own included), 8 are newly refused and none is newly let
  through. Three are probes of `/proc/self` by the main session; five are everyday ones that leave `/proc` out of a search (58). The
  3,093 that subagents ran were also judged as a reviewer's: 561 are newly refused, nearly all for `cd`, as the ADR decides, and the rest
  mostly for `grep -n ""`;
- of the 58 new test cases 47 fail on 5fcc43a's kit and 11 pass: 3 commands that must keep passing and 8 that the old kit refused too. Two
  of the 8 are the cases for 53, which fail once the rule is taken out. Nine cases are gone: eight hidden commits that are minors now, and
  `cd pkg && ls`, which is refused now;
- 12 of the new rules were taken out of a copy one at a time, with the matching test files run: 9 were noticed, 3 weren't (see the minors);
- git, gh, rg, grep, file and pytest showed their side on harmless files and a harmless variable. `git stripspace` stood in for git's
  reading of blank lines; no commit was made.

In the ninth round, against 142180c's kit:
- about 4,230 accepted commands in the reviewers' form and 6,100 in the commit form showed no misreading. The one difference, `2>&1||ls`,
  is the test's own: bash never reaches the `ls`. Of about 1,710 random scripts that ran, 36 differed, and 142180c's kit let all of those
  through too;
- of 4,334 different Bash commands of this project's sessions (this round's own included), 5 pass again, all with find's `-path
  "/proc/*"`, and 4 are newly refused: three list or read `/dev/fd`, and one is a reviewer's search for the text `/proc/` (70). Of the
  3,172 that subagents ran, judged as a reviewer's, 3 are newly refused, which are among those 4;
- of the 86 new test cases 65 fail on 142180c's kit and 21 pass: 3 commands that must keep passing and 18 refusals that the old kit had
  too. Six cases are gone, all wrapper forms that are minors now. The guard refused to let the new test files be copied over the old kit
  in a scratch clone, so this time each case was given to the old kit's functions in memory; the two tests that plant a file and the
  gate's were judged by what the old functions do;
- 28 of the new rules were taken out one at a time, in memory, and every parametrised case judged: 25 were noticed. The empty word's
  message has a test outside that set, so two weren't (see the minors);
- cat, diff, file, grep, rg, sort, wc, pytest and bash showed their side on harmless files. No command that reads a process's environment
  or a credential file was run.

### Still open: 7 blockers and 5 majors

All are in the builder kit. "Regression" means against the kit at 142180c, by the ADR's rule. The guard results are for the hooks alone.
`⏎` stands for a new line.

| # | Severity | Where | Finding | Evidence |
| --- | --- | --- | --- | --- |
| 63 | blocker, regression | `bash_guard.py:176` | The exception for find's patterns holds after every program, and for reviewers and the verifier too. `cat -- -name /proc/self/environ`, `grep -a -regex /proc/self/environ` (grep reads `-r -e gex`), `diff -path /proc/self/environ README.md` and `rg TOKEN -path /proc/self/environ` pass, and each would print a process's environment. Found by all three. Fix: only where the program is find, and never for these agents. | probed; the four programs read a harmless file that way |
| 64 | blocker, regression | `policy.toml:108`; `bash_guard.py:160` | From the fix of 57: a glob on `.env` is read only in rg's `-g` at a word's start or in a word of its own, and only with a leading `*`. For reviewers too these pass now: `grep -rn --include='*.env.local' KEY packages`, `rg -ig'*.env.local' KEY`, `rg -g='*.env.local' KEY`, `rg -g'packages/*.env.local' KEY`, `git grep --no-index KEY -- '*.env.local'`; in the main session also `find . -name '*.env.local' -exec cat {} +` and `grep -r KEY secrets*/`, whose slash gets lost. The ADR says that `*.env.local` is read in a glob. The sandbox hides these files only at the project's root. Found by all three; the security-reviewer rates it a major. Fix: put the glob back for every program, and leave out only what 57 needs: `--exclude`, the allowed names and a `-name` without `-exec`. | probed; grep and rg found a harmless hidden file with all but the pathspec and `-exec` forms |
| 46 | blocker | `bash_guard.py:239`, `:155` | Two ways are left. (1) An argument spelled like a program counts as one: `file pytest -kf.env.local`, `rg git log -Sf.env.local`, `grep git log -Gf.env.local README.md`. (2) The run of short options stops at rg's and ugrep's `-.`: `rg -.f.env.local x docs`. Older than this diff. The first found by all three, the second by two. Fix: take the letters from the program that runs, and go on past `.`. | probed; file, rg and grep read a harmless file that way |
| 51 | blocker | `policy.toml:116`; `bash_guard.py:149` | `/proc` is refused, but not the way there. (1) `grep -rsa --include=environ TOKEN /`, `rg -uuu TOKEN /` and the same with `../../../..`. (2) A `:` in a folder's name splits the path, so neither part leads to `/proc`: `cat /sys/devices/LNXSYSTM:00/../../../proc/self/environ`. Older than this diff. The first found by all three. Fix: refuse a folder above `/proc`, and check the whole word too. | probed in the guard. For (2) the same path to a harmless file under `/etc` worked. For (1) a search from `/` wasn't shown to enter `/proc`: rg listed no file there in the time given, and grep didn't finish |
| 65 | blocker | `bash_guard.py:1180` | sort and wc take file names from their input, so the guard never sees the path: `echo -ne '/pro\x63/self/environ\0' \| sort --files0-from=-`. So does grep's `--from`, for the verifier too. Older than this diff. Found by two. Fix: refuse `--files0-from` and `--from`, or those programs. | probed; sort, wc and grep read a harmless file that way |
| 66 | blocker | `bash_guard.py:1258` | A reviewer's `uv run pytest --collect-only` takes any path, and pytest imports the file, so it runs: `uv run pytest --collect-only -s --rootdir=. /tmp/x/marker.py`. Older than this diff. Found by the security-reviewer alone, whose command, without `--rootdir=.`, stops at the project's settings. Fix: only paths in the project's test folders, and no `--pyargs`, `--rootdir`, `--confcutdir` or `-l`. | probed; a harmless file outside the project was imported and printed a harmless variable |
| 56 | blocker | `commit_gate.py:129` | The characters are right now, but the gate also strips blanks at the message's start, which git keeps: `git commit -m ' feat(x): y [P0-13]'` passes, and git's subject starts with the space, which the pattern for messages doesn't allow. Little harm. Older than this diff. Rated a blocker and a minor. Fix: drop only blank lines at the start. | probed; git's side with `git stripspace` |
| 67 | major, regression | `policy.toml:113`; `bash_guard.py:204` | From the fix of 58, in the main session: `cat /proc/net/../environ` (`/proc/net` is a link to `self/net`), `cat /proc/{self,1}/environ`, ``cat /proc/`pgrep -n bash`/environ`` and `find / -path '/proc/[0-9]*/environ' -exec cat {} +` pass now. Found by all three. Fix: refuse any path under `/proc` that ends in `environ`, and one whose first folder can't be read. | probed; the link was looked at |
| 68 | major, regression | `_lib.py:682` | From the fix of 60: as `${...}` is one word now, the options in it are no longer seen, though bash makes words of them: `git -C . push ${R:-origin --force} HEAD` and `git reset ${X:-HEAD --hard --quiet}`. So is the call in bash 5.3's `x=${ git -C . push --force; }`. The subcommand can be read in all three, so the ADR's minor for hidden ones doesn't cover them. Found by the security-reviewer alone. Fix: read the words in it for git's arguments, and `${ ` as a substitution. | probed; bash 5.3.9 splits and runs them as said |
| 69 | major, regression | `_lib.py:977`, `:980`, `:938` | The one hidden form still refused passes in places the ADR names: `case $(uname -s) in Linux) $GIT commit ...`, a pattern such as `$a)` on a line of its own, `then` after `}` or `]]`, `a=(x y) $GIT commit`, and git's own `--exec-path=...` before commit. Found by two. Fix: step over the case's subject and an array's parentheses, take an unread pattern, look after `then` and the like, and add the option. | probed; bash's side run with a stand-in for the case, `then` and array forms |
| 70 | major, regression | `policy.toml:113`, `:116` | The text `/proc` can't be searched for: `grep -rn '/proc' docs`, `rg '/proc/' .claude` and `git log --grep=/proc` are refused, for reviewers too, and so are `du --exclude=/proc /` and `ls /proc`. A reviewer of this project has run such a search. The ADR does say that `/proc` itself is refused and that a search's text is read like any word, but the note on this round lists as refused before only names of credentials. `grep -rne/proc docs` passes. Rated a major by two and a minor by one. For the person to decide. | probed; replayed |
| 71 | major, regression | `bash_guard.py:227` | The search letters are listed for too few programs: `just test ui -ksecrets` (the project's own way to run pytest), `git reflog -Ssecrets`, `git stash show -Gsecrets`, `zgrep -esecrets` and `git --attr-source HEAD log -Ssecrets` are refused now. Found by the code-reviewer, the last by the pattern-reviewer. Fix: add them, and use the one list of git's options. | probed |

What they have in common:
- The form for `git commit` was read right in every random command; 56 is the gate's own handling of the message's start.
- 46, 51, 63, 64, 65 and 66 are one problem: the reviewers' list allows general programs, and the guard has to know how each of their
  options names, finds or runs a file. Four of these six (46, 51, 63, 64) are other forms of findings of round 8. Adding forms one by one
  will probably leave more for the next round.
- 64, 67 and 68 are each the cost of a fix in this patch.

For the person to decide:
- whether the reviewers' and the verifier's list gets shorter. Recommended: yes. Take off `sort`, `file`, `diff`, `rg`, `tree`, `stat`,
  `uniq` and `uv run pytest`. Keep `cat`, `head`, `tail`, `wc`, `cut`, `ls` and `grep`, each with a short list of allowed options, as `git
  commit` has, and only with paths that resolve inside the project. That would end 51, 63, 65 and 66 for these agents, and 46 and 64 but
  for what those few options allow. The cost is small: in this project's sessions the reviewers ran `grep` about 2,200 times and `cat`
  about 1,770 times, `rg` and `uv run pytest` between 20 and 60 times each where they are among a reviewer's 22 most used, and the other
  programs to be dropped aren't;
- or to take the tokens out of the environment that commands see, which makes `/proc` harmless whatever the guard misses (51, 63, 67, 70).
  Whether the environment holds one still wasn't looked at;
- 70: with either of these the main session's rule can shrink to paths that end in `environ`, and a search for `/proc` passes again.
  Otherwise, say in the ADR that it joins its text to `-e`;
- 56, 68, 69 and 71 need small fixes. For 69 the ADR could instead name fewer places;
- as in the earlier rounds, the fix comes as a kit patch that the person applies. None was made here.

### Findings of the eighth round

State after PR #45.

| # | Finding | State |
| --- | --- | --- |
| 54 | gh's `--jq`, `--template` and `--web` for the verifier | fixed |
| 46 | `.env` files after `-k`, `-S` or `-G` | the reported forms are fixed; open through others |
| 51 | `/proc/self/environ` spelled otherwise | the reported forms are fixed; open through others, and 63 |
| 55 | pytest's `--rootdir` printed a variable | fixed; 66 is another gap in pytest's arguments |
| 56 | The gate's blanks weren't git's | the characters are fixed; open at the message's start |
| 48 | Ordinary commands with the word commit refused | fixed; it caused 69 |
| 57 | Globs for credential files refused ordinary searches | fixed; it caused 64 |
| 58 | All of `/proc` refused | fixed; it caused 63 and 67 |
| 59 | An assignment from the project's folder hid the program | fixed |
| 60 | `${GIT:-env git} commit` | fixed; it caused 68 |
| 61 | A push, reset or merge through a variable | a minor by the amended ADR; `git -c hook... $(echo merge)` is refused again |
| 62 | Tests that couldn't show 54 | fixed |

### Findings of the seventh round

State after PR #43.

| # | Finding | State |
| --- | --- | --- |
| 25 | Commits that pass both hooks | closed: the reported forms are refused, other hidden ones are minors by the amended ADR |
| 43 | The word commit was looked for only in the code at hand | closed by the amended ADR; `$GIT commit` in nested code is refused |
| 44 | A wrapper's program was missed | fixed for a variable before commit; xargs and `env -S` are minors now |
| 45 | `((`, a quoted `(` and an alias hid the program | the first two are fixed; the alias is a minor now |
| 46 | `.env` files named after a digit or in a glob | the reported forms are fixed; open through `-S`, `-G` and `-k` |
| 47 | A reviewer's `cd` before a relative `checks.py` | fixed: `cd` is off the list |
| 48 | Ordinary commands with the word commit refused | the reported ones pass; open through others. `"$VENV/bin/pytest" -k commit` is refused by both kits |
| 49 | `git -C $(git rev-parse --show-toplevel)` refused | fixed; it caused 59 |
| 50 | `git-commit` by its path | fixed as a command's first word; the rest is a minor |
| 51 | `/proc/self/environ` | fixed in that spelling; open through others, and it caused 58 |
| 52 | `eval` in `<(...)` hid a credential file | fixed |
| 53 | No test for `=~` and `:~` | fixed: without either, a test fails |

### Findings of the sixth round

State after PR #41.

| # | Finding | State |
| --- | --- | --- |
| 25 | Commits that pass both hooks | the reported forms are fixed; open through others |
| 33 | `-a` after a redirection's continued target | fixed |
| 34 | A continued `~` | fixed; its two halves still have no test (53) |
| 35 | Empty words in the lists | fixed |
| 36 | `strip()` took more than bash's blanks | fixed |
| 37 | Everyday commands refused | fixed as reported; others in 48 |
| 38 | xargs and git matched as text | fixed outside commands that hold the word commit; the rest is in 48 |
| 39 | Every tail of a short option's word was tried | fixed as reported, with 46 as its cost |
| 40 | A quoted parenthesis in `"$((...))"` hid a later cd | fixed |
| 41 | A heredoc in `<(...)` was refused | fixed; it caused 52 |
| 42 | An assertion that couldn't fail | fixed |

### Findings of the fifth round

State after PR #39.

| # | Finding | State |
| --- | --- | --- |
| 18 | The gate joined lines inside a message's heredoc | fixed; 33 has the effect of 24 by another way |
| 24 | Negated and shortened commit options | fixed: a commit takes only listed options |
| 7a | `find -rm` deleted for a reviewer | fixed: `find` is off the list; 35 is another gap in the lists |
| 23 | `#` in `[[ =~ (#...) ]]`, after `$'...\'...'`, and in `shell_words` | a minor by the amended ADR; not changed (probed again) |
| 28 | `${line%%{*}` hid a later cd | fixed; 40 has the same effect by another way |
| 25 | A commit through a variable | the reported forms are fixed; open through others |
| 29 | `.env.local` read without being named | the option form is fixed, with 39 as its cost; the sandbox hides the file from `rg -uuu` |
| 30 | The gate's assertion couldn't fail | fixed; 42 is a new one |
| 31 | No test for the commit's `~` rule | fixed for a `~` at a word's start; the rest is in 34 |
| 32 | Options after an unquoted `$(...)` | a minor by the amended ADR; not changed (probed again) |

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
`((ls); cd docs; ...)`, `gh run view --web` (all probed again), the gaps in ADR 0028's "Blueprint change", and CLAUDE.md on pyproject.toml. PR #39: round 5's
over-refusals (`"$((1 << 2))"`, `for ((...; i<<=1))`, a quoted heredoc that shows `cat <<EOF`, `PYTHON = str(1)` under `PY` outside
`$(...)`, `tee` with `$(date)` in the text, `gh run list -w`, a message that ends in a backslash), `(( a << b ))` before a continued
line, `git commit --e`, `> /tmp/x'-a'` (all probed again), `WORD_BREAK`, the second backquote loop, pytest's two leftover checks, and
the four edits of the ADR's "Blueprint change" that didn't fit. PR #41: gh's `--jq` and `--template`, `git diff --name-only | xargs git add`, the
subject with a vertical tab or U+2028, `COMMIT_SHORT_PICKS`, the doubled pattern for git, and what the ADR and policy.toml say about `.env.*`
(all probed or read again). PR #43: the seventh
round's empty words for the verifier, `gh run list -btask/P0-13` and `-wtest.yml`, `[[ $x =~ ^(commit|push)$ ]]`, messages with CRLF, the
subject as
git's first paragraph, `/usr/bin/time $GIT commit`, `nohup -- $GIT commit`, `uv run $GIT commit` and `find . -exec $GIT commit` (all probed
again), and
the lists of wrappers and program places, which are gone. PR #45: `git-commit` by its path after an assignment or `then`, `cat
"$PWD"//secrets/key`, the message for an empty word, the reasons of the new refusals in `test_git_commands.py`, backquotes in double
quotes, `~+` and `CLAUDE_PROJECT_DIR` (all probed again or shown by mutation).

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
- Fifth round, still let through (probed again; rare or written to evade): `rm -rf docs>/dev/null` and `(rm -rf docs)>/dev/null`, as
  the redirection sticks to the word; `bash -c -e '...'`; code piped from a heredoc to a shell on the line after its delimiter;
  `echo $(case x in x) rm -rf docs;; esac)`; `(rm -rf docs)# it's`. By the amended ADR, 23 and 32 belong here too.
- Fifth round: no test fails without the arithmetic and the `${...}` branches of `join_continuations` and `substitution_end` (switched
  off in a copy then; not repeated).
- Sixth round, let through (older than that diff): a reviewer's `cat docs/../secrets/key`, `cat .//secrets/key` and the absolute path, which
  the sandbox stops; `uv run pytest --collect-only -W error::some.module.Name`, which imports the module; `v="${v#'"'}"`, which hides what
  follows; `{git,commit,-n}`, `git c?mmit`, `git submodule foreach 'git commit ...'`, `trap 'git commit ...' EXIT` and other commits written
  to evade.
- Sixth round, over-refusal: `git commit -h`.
- Sixth round: `WRAPPERS`, `COMMIT_LONG` and `COMMIT_SHORT` are lists in scripts; `a-continued-amend` and `--no-ve\⏎rify` don't prove the
  continuation rule, which other tests do (read).
- Seventh round, still let through (probed again): `env -S 'git commit -n'`, `alias g="$GIT"`, `git com$(echo mit)`; not probed again:
  `flock /tmp/l -c 'git commit -n'` and a `-c` alias in a variable.
- Seventh round, tests: `git push$(echo) --force` is refused by another rule. No test failed without a redirection with a space before its
  target, backquotes in arithmetic, a backquote after git's option, or `-C$(...)` (taken out in a copy then; not repeated).
- Eighth round, still let through: `git 2> >(cat) commit -n` (probed again; the ADR names it now) and `echo x > $(git rev-parse
  --show-toplevel)/pyproject.toml`, which the sandbox stops (not probed again).
- Ninth round, let through (probed): `nohup -- $GIT commit`, a regression the ADR's words leave open; `grep -rn KEY secrets*` and `cp -r
  secrets* x`, as the ADR decides that a glob counts only before a slash, a regression too; and by both kits `rg -g'{.env.local,x}' KEY`
  and `cd packages && cat ../secrets/key`, which the sandbox stops at the root.
- Ninth round: `cat /dev/stdin` is refused for a reviewer only when the hook's own input is a pipe, as the guard resolves the link for
  itself and not for the command. In the main session's probe, where it was a file, it passed. No leak was found in it.
- Ninth round, cost: `git -C git -C git ...` takes a time that grows with the square of its length, in both kits (4,000 repeats: 7.5 s of
  the hook's 10; a timeout blocks). No other long command tried was slow.
- Ninth round, tests: no test fails without git's options that take no value, or without the redirection, in `hidden_git_commit` (taken
  out in memory). The docstring of `test_git_commands.py` and the comment on `git_refused` in policy.toml still promise that every other
  way to commit is refused (read).
- Ninth round: git's options are walked by three loops and listed twice, and what may stand before a program in four lists (read).
- Fourth round: the three patterns of PR #35 (`PLAIN_WORD`, `PLAIN_REDIRECT`, `_COMMIT_*`) are in scripts too, as below.
- `just verify` runs in fixed order on one process until P1-12 adds pytest-randomly and pytest-xdist; it says so now.
- Section 23 lacks hooks and rules added in this phase.
- Patterns live in scripts instead of policy.toml, and the third round's diff moved more there (`bash_guard.py:515`, `:857`); `max_rounds` is read by nothing; helpers are duplicated in the hooks and their
  tests.

Docs:
- The "Blueprint change" texts of ADRs 0024 to 0028 were never applied, nor was the new skip rule. The person updates the
  live doc and runs `just blueprint-sync`, best before Phase 1, whose plans read sections 0, 5, 14 and 22.
- ADR 0028: every text that its "Blueprint change" replaces stands in section 23 word for word. Three edits fit loosely: the new sandbox
  text puts four sentences between the guardrail files and "those files", which means them; "and the ruleset on main" in the risk
  table names no place and gives a second "and"; and section 22 counts its records ("The first twenty-three records"), with 0024 to
  0027 missing from the table too. The Decision says that no commit runs past the gate's hook, while the Consequences name scripts,
  aliases and functions that do. Seventh round: line 79 still says without its new limit that a program runs by its name; "Not covered"
  doesn't name `$GIT push --force`, which the new scope lets through; the third amendment doesn't mention gh's `--jq`; the text for section
  23 leaves out `<(...)`, redirection targets, xargs and aliases; and that the sandbox hides `.env` files holds for the project's root only,
  as the `Read` rules name no other folder (read; no file was planted). Eighth round (read): PR #43 corrects the sentence on commits
  and names `$GIT push --force`. Ninth round (read): PR #45 corrects those points. Still to fix: the sentence on globs (64) and the one on
  working out `..` as the kernel does (67); "refused with one message", as there are several now, and `just verify ''` gets one that
  doesn't name the empty word; and that `$((` holds arithmetic stands only in the amendment's note.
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

For the person to decide; no Phase 1 task file was changed. Written in the first round; PRs #29 to #45 touch no Phase 1 task file.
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
