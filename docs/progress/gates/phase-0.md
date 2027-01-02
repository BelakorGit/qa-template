# Phase 0 exit gate

**Status: BLOCKED (eighth round, 2027-01-02).** Every check is green and the product passes, but in the builder kit 5 blockers
and 7 majors are open, judged by ADR 0028 as amended a fourth time. Of round 7's twelve findings, 25, 43 to 45, 47, 49, 50, 52 and 53
are closed; 46, 48 and 51 are open through other forms. Eight of the twelve open findings are regressions of this patch. Judged: main
at 142180c. The first round (2026-12-30) read the phase's diff, `1c41a6b..c9dfb87`; the second what changed up to 9d735fd (PRs #29, #30
and #31); the third the kit's changes up to 31dc341 (PRs #32 and #33); the fourth up to 3807b8f (PR #35, with ADR 0028); the fifth up
to 7c427c3 (PR #37); the sixth up to fdd3ebe (PR #39); the seventh up to 5fcc43a (PR #41); the eighth the kit's changes since (PR #43).
The product hasn't changed since round 2.

## Checks

| Check | Command | Result |
| --- | --- | --- |
| Tasks done | `python3 .claude/hooks/checks.py phase 0` | P0-01 to P0-12 and P0-14 done |
| `just check` in CI on main | `gh run view 53277706979` | green at 142180c (workflow `check`, then the history scan) |
| Builder kit in CI | `gh run view 53277706935` | green at 142180c (`claude-config`) |
| Windows in CI | `gh run view 53023566188` | green at 9d735fd (`check-windows`, by hand): 316 passed, 5 skipped. Not run at 142180c; since then only the kit, AGENTS.md, CLAUDE.md and docs changed |
| Runner image in CI | `gh run view 53021553210` | green at c03c5a3, with both scripts parsed by bash 3.2; nothing in its path filter changed since |
| `just check` three times | verifier, 2027-01-02, the bare recipe, one at a time | exit 0, 0 and 0 at 142180c, by its report; each run 321 framework tests and 924 kit tests passed, none failed or skipped. Each run moved to the background and was waited for; the next started after it. In each, the sandbox refused registry.npmjs.org, and no check failed |
| `qakit doctor` on a fresh clone | `git clone` from GitHub, then `uv run --directory <clone> qakit doctor` | exit 0 at 142180c, without `just setup`; uv's cache was warm |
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

### Still open: 5 blockers and 7 majors

All are in the builder kit. "Regression" means against the kit at 5fcc43a, by the ADR's rule. The guard results are for the hooks alone.
`⏎` stands for a new line.

| # | Severity | Where | Finding | Evidence |
| --- | --- | --- | --- | --- |
| 54 | blocker, regression | `bash_guard.py:1054` | The verifier can use gh's `--jq`, `--template` and `--web` again. (1) The letters are read only when the whole word is letters and digits, so a joined value hides the option: `gh run view 123 --json jobs -q=env`, `-qenv.GH_TOKEN`, `gh run list -t'{{.}}'`, `gh run view 123 -w=true`. (2) In `gh run list`, `-a` is `--all` and takes no value, but the guard stops there: `-aqenv`, `-aq env`. jq's `env` prints the environment. Found by all three. Fix: read the letters from the word's start, up to the first one that takes a value, with a list for each subcommand. | probed; gh's help read, and gh ran `-aq length` and `-q=length` |
| 46 | blocker, regression | `bash_guard.py:146` | The search for a file after short options stops at `S`, `G`, `k` or `e` in every program, but in some they take no value: `file -kf.env.local`, `rg -Sf.env.local x`, `grep -Gf.env.local x README.md`, `git grep -Gf.env.local x`, for reviewers too. Found by all three. The sandbox hides these files where it runs; the devcontainer has none. Fix: tie the letters to the program: `-S` and `-G` to git's log, diff and show, `-k` to pytest, `-e` to grep, rg and sed. | probed; file, rg and grep read a harmless file that way. A fourth example, `grep -kf`, passes the guard too, but this shell's grep refuses it |
| 51 | blocker | `bash_guard.py:164`; `policy.toml:108` | The environment is still readable, for reviewers and the verifier: `cat //proc/self/environ` (`normpath` keeps two leading slashes), `cat ../../../../../proc/self/environ`, `cat /dev/fd/../environ`, and `grep -rs TOKEN /proc`, as the folder itself isn't matched. Older than this diff. The security-reviewer rates it a blocker, the other two a major. Fix: join the path to the project's folder, normalise it, make one leading slash of two, and match `/proc` itself and `/dev/fd/..`. | probed in the guard; that `//proc` is `/proc` was tried on `uptime` |
| 55 | blocker | `bash_guard.py:1105` | `uv run pytest --collect-only '--rootdir=$GH_TOKEN'` prints that variable for a reviewer, as pytest itself expands variables in `--rootdir` and names the folder it can't find. Older than this diff; the same effect as gh's `--jq`. Found by the security-reviewer alone. Fix: take `--rootdir` off the list, or refuse a `$` in pytest's arguments. | probed in the guard; run in a scratch folder with a harmless variable, which pytest printed |
| 56 | blocker, partly a regression | `commit_gate.py:126` | The gate takes more characters for blanks than git: a line with only a no-break space, a vertical tab, a form feed or U+2028 ends the subject for the gate and not for git, so git's subject goes on into the body. 5fcc43a's kit let that through too; new is a no-break space at the subject's end. Little harm, as the task id still stands in it, but a misreading in the commit's form is a blocker by the ADR. Rated a blocker, a major and a minor. Fix: strip only space, tab, carriage return and newline. | probed; git's side with `git stripspace` |
| 48 | major, regression | `_lib.py:934` | The reported commands pass, but the new check looks at every word with a `$` or a backquote, arguments too, and passes over any option. So these are refused now: `echo "$x" commit`, `uv run pytest "$f" -k commit`, `git log "$base"..HEAD --grep commit`, `grep -n "$pattern" commit`, `for x in "$a" commit push; do ...`, `awk '{print $1}' commit`; for reviewers, `git grep -n -e 'foo$' -e commit`. The ADR says "where git's name stands" and "only git's own options". Found by all three. None of this project's real commands is hit. Fix: start only where a program can stand or right after git, and list git's options. | probed |
| 57 | major, regression | `policy.toml:107`, `:109` | The globs for credential files match ordinary searches, for reviewers too: `rg 'secrets?' packages`, `grep -rn 'secret*' packages`, `find . -name '*.env'`, `grep -rn --exclude='*.env' KEY packages`, `echo '*.env' >> .gitignore`; and `git ls-files '*.env.example'` and `ls *.env.example`, as the list of allowed names has no glob. A commit's `-m'secrets: ...'` without a space is refused now too, as the form with a space was before. Found by all three. Fix: a glob on `secret` only with a slash after it, the same glob in the allowed names, and no check of `--exclude`. | probed |
| 58 | major, regression | `policy.toml:108` | The ADR says a process's files, but all of `/proc` except nine files is refused: `cat /proc/sys/fs/inotify/max_user_watches`, `cat /proc/net/tcp`, and `find / -name x.py -not -path "/proc/*"`, a form that this project's sessions have used five times. Rated a major by two reviewers and a minor by one. Fix: match only `self`, `thread-self`, a number, a variable or a glob that a path opens, not the value of `-path`. | probed; replayed |
| 59 | major, regression | `bash_guard.py:641` | As `hollow` now keeps `$(git rev-parse --show-toplevel)`, its words stand before the program after an assignment: `R=$(git rev-parse --show-toplevel) find -delete` passes, and `R=$(git rev-parse --show-toplevel) grep -rn install docs/` is refused. `rm`, `tee`, `sed -i`, `dd` and `find docs -delete` after the same assignment are still refused. Fix: keep the folder only in the text that the git calls are read from. | probed |
| 60 | major, regression | `_lib.py:932` | The one hidden commit that the ADR still refuses passes when the variable's default holds a space: `${GIT:-env git} commit -n -m 'x'`, as `shell_words` splits `${...}` there. Fix: read `${...}` whole. | probed; bash's side run with a stand-in |
| 61 | major, regression | `bash_guard.py:938` | Not commits, so the ADR's exception doesn't cover them: `g=git; $g push --force origin task/P0-13; echo "commit pushed"` and `c=reset; git $c --hard; echo "commit undone"` were refused before, by the accident that they hold the word commit, and pass now. Without the word both kits let them through. `git -c hook.prek-managed-pre-commit.enabled=false $(echo merge) x` passes now too, as a call with a hidden subcommand is dropped before its `-c` is judged. The ADR contradicts itself: "Not covered" names the first two, its rating rule exempts only commits. For the person to decide. | probed |
| 62 | major | `tests/test_bash_guard.py:570` | The tests for gh's letters can't show 54: `-btask/P0-13` and `-wtest.yml` are allowed only because of their `/` and `.`, and the refused `-qenv` and `-vq env` hold letters only. Fix: add 54's examples. | read; 54 shows it |

What they have in common:
- The words of both certain forms are read right: no reviewer and no random command found a difference from bash. What is open there is what
  the reviewers' list lets a program do (54, 46, 51, 55) and which characters the gate takes for blanks (56).
- The removal of the hidden-program check worked: with the new rating it closed 25, 43, 44 and 45, and what is left of it (48, 60, 61) is small.
- 46, 54, 57, 58 and 59 have one cause: a rule written for one program or one place applies to all of them.

For the person to decide:
- 61: recommended is that the ADR's rating rule also names a push, reset, clean or merge that is hidden from the guard, as "Not covered" does.
  The ruleset protects main; a task branch could be overwritten, or uncommitted work lost. Then 61 stops blocking;
- 51: whether the reviewers and the verifier need `/proc` and files outside the project at all. Recommended: refuse for them any path that
  leads to `/proc` or `/dev/fd`, without exceptions, and keep for the main session a rule on a process's files only, which also ends 58 there. Or
  take the tokens out of the environment that commands see, which ends 51, 54 and 55 at the source; whether the environment holds one wasn't
  looked at;
- 48: recommended is the short rule as the ADR words it, only where a program can stand and with git's options listed;
- the others need small fixes, each with the examples above as tests. As in the earlier rounds, the fix comes as a kit patch that the person
  applies. None was made here.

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
the lists of wrappers and program places, which are gone.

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
- Eighth round, let through by both kits (probed): `git-commit` by its path after `env`, an assignment or `then`, though the ADR names no such
  limit; `git 2> >(cat) commit -n` and `... push --force`, as a process substitution is no target to the guard; `echo x > $(git rev-parse
  --show-toplevel)/pyproject.toml`, which the sandbox stops; `cat "$PWD"//secrets/key`, `cat ../qa-template/secrets/key` and absolute paths
  with `//` or `..`.
- Eighth round, by the ADR's own words: a reviewer's `grep -n "" file` is refused for its empty word, but the message only says that the command
  isn't on the list.
- Eighth round, tests: the new refusals in `test_git_commands.py` check only that the command is refused, not why. No test fails without
  backquotes in double quotes being read whole, `-w` being a value in `gh run list` only, or `~+` and `CLAUDE_PROJECT_DIR` in `project_path`
  (taken out in a copy). The docstring and a comment of `test_git_commands.py` and one of `test_bash_guard.py` still describe the removed
  check (read).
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
  and names `$GIT push --force`. Still to fix: "a process's files under `/proc`" and "a search's text (`-S`, `-G`, `-k`, `-e`)" don't
  describe the code (46, 58), and the latter holds only for a value joined to its option; the text for section 23 leaves out `/proc`; and the
  one-line subject stands only in the amendment's note.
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

For the person to decide; no Phase 1 task file was changed. Written in the first round; PRs #29 to #43 touch no Phase 1 task file.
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
