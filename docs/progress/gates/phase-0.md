# Phase 0 exit gate

**Status: BLOCKED (sixth round, 2027-01-01).** Every check is green and the product passes, but in the builder kit 6 blockers
and 5 majors are open, judged by ADR 0028 as amended. Of round 5's ten findings, 18, 24, 7a, 28, 29, 30 and 31 are closed as reported,
23 and 32 are minors now, and 25 is open through other forms. Of the other ten findings open now, eight are regressions of this
patch, at least in part. Judged: main at fdd3ebe. The first round (2026-12-30) read the phase's diff, `1c41a6b..c9dfb87`; the second what changed
up to 9d735fd (PRs #29, #30 and #31); the third the kit's changes up to 31dc341 (PRs #32 and #33); the fourth up to 3807b8f (PR #35,
with ADR 0028); the fifth up to 7c427c3 (PR #37); the sixth the kit's changes since (PR #39, which amends the ADR again). The product
hasn't changed since round 2.

## Checks

| Check | Command | Result |
| --- | --- | --- |
| Tasks done | `python3 .claude/hooks/checks.py phase 0` | P0-01 to P0-12 and P0-14 done |
| `just check` in CI on main | `gh run view 53200451218` | green at fdd3ebe (workflow `check`, then the history scan) |
| Builder kit in CI | `gh run view 53200451250` | green at fdd3ebe (`claude-config`) |
| Windows in CI | `gh run view 53023566188` | green at 9d735fd (`check-windows`, by hand): 316 passed, 5 skipped. Not run at fdd3ebe; since then only the kit, AGENTS.md, CLAUDE.md and docs changed |
| Runner image in CI | `gh run view 53021553210` | green at c03c5a3, with both scripts parsed by bash 3.2; nothing in its path filter changed since |
| `just check` three times | verifier, 2027-01-01, the bare recipe | exit 0, 0 and 0 at fdd3ebe, by its report; each run 321 framework tests and 800 kit tests passed, none failed or skipped. Its first attempt overlapped two runs (exit 0 too), which don't count; it then ran three new ones, one at a time. In each, the sandbox refused registry.npmjs.org, and no check failed |
| `qakit doctor` on a fresh clone | `git clone` from GitHub, then `uv run --directory <clone> qakit doctor` | exit 0 at fdd3ebe, without `just setup`; uv's cache was warm |
| What the sandbox hides (for 29) | `rg -uuu -l --max-depth 2 QA_PROBE_MARKER .`, once, in the main session | lists neither `secrets/probe.txt` nor `.env.probe`. `.env.probe` gave "Permission denied": the sandbox puts a null device in its place. ADR 0028 expected it to be listed |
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

### Still open: 6 blockers and 5 majors

All are in the builder kit. "Regression" means against the kit at 7c427c3, by the ADR's rule: refused there and let through now, or an
ordinary command let through there and refused now. The guard results are for the hooks alone. `⏎` stands for a new line.

| # | Severity | Where | Finding | Evidence |
| --- | --- | --- | --- | --- |
| 25 | blocker | `_lib.py:849`, `:857`; `bash_guard.py:633`, `:637`, `:877`, `:879` | The reported spellings are refused, but commits still pass both hooks, `-n` included, though ADR 0028 says none does. (1) An ordinary form: `git -C $(git rev-parse --show-toplevel) commit -m 'x'`. An unquoted `$(` ends the words of the git call, so no commit is seen; `git $(echo commit)` and `git -c user.name=$(whoami) commit` are the same, and so are `git -C $(...) push --force` and `reset --hard`. Quoted, all are refused. (2) `${GIT:-/usr/bin/git} commit`: the word is cut at its last `/` before the `$` is looked for. (3) A program after something `command_word` doesn't skip: `g() { $GIT commit ...; }`, `>/dev/null $GIT commit`, `time -p $GIT commit`, `case x in x) $GIT commit`. (4) `xargs /usr/bin/git`, `xargs $GIT`, `alias g=/usr/bin/git`. Older than this diff. The code-reviewer rates it a blocker, the other two a major as in round 5. Fix: take an unquoted substitution as one unknown word, and find the program where a command starts (`starts_a_command` knows most of these places). | probed; bash's side run for three forms |
| 33 | blocker, regression | `_lib.py:1053` | A redirection's target followed by a line continuation counts as finished: in `git commit -m '...' > /tmp/x\⏎-a`, bash writes `/tmp/x-a` and git gets no `-a`, while both hooks read `-a`. The gate then no longer reports changed files that aren't staged (`commit_gate.py:87`), so git commits other content than was verified, the effect of 24. Round 5's gate read it right. The new test covers only `> /tmp/x'-a'`. Fix: after a target, want a blank or the end. | probed on both gates; bash's side run |
| 34 | blocker, regression | `_lib.py:1070` | The rule on `~` looks at one piece of a word, and a line continuation now splits a word into pieces. In `git commit -m '... [P0-13]' -m x=\⏎~`, and with `--trailer` or `x=a:\⏎~`, git gets the home folder's path where both hooks read `~`. The effect is small, as only the body, the author or a trailer can change. Its `=~` and `:~` halves have no test. Fix: refuse a continuation inside a word, which closes 33 too. | probed; bash's side run |
| 35 | blocker, partly a regression | `bash_guard.py:1008`, `:1058` | An empty word slips through the lists, as the words are joined with blanks and matched with `\s+`. Reviewers: `python3 '' .claude/hooks/checks.py next` passes, and python runs the `__main__.py` of the current folder instead, such as the one in `packages/qakit/src/qakit/cli`. Verifier, a regression: `gh run '' view --job 456 --web` passes, as the check now wants `view` among the first two words; gh still runs `run view`. Fix: refuse an empty word before the list is matched. | probed; python run with a harmless file, gh with a repository that doesn't exist |
| 36 | blocker by the ADR's letter | `_lib.py:1019` | `command.strip()` takes more than bash's blanks: after `git commit -m '... [P0-13]'`, a carriage return or a no-break space stays in the message or becomes one more path, and the hooks don't see it. No harmful effect was found: git refuses the path unless a file has that name. Older than this diff. The security-reviewer rates it a blocker, the other two a minor. Fix: `strip(" \t\n")`. | probed; bash's and git's side run |
| 37 | blocker, regression | `bash_guard.py:867` | `hidden_program` refuses everyday commands, because it splits with `shlex` and takes the wrong word for the program. Substitutions in assignments: `dir=$(dirname "$f")`, `x=$(cat $f)`, `i=$(( $i + 1 ))`, `files=("$a" "$b")`. Arithmetic: `if (( $n > 3 )); then ...`. A case pattern on a line of its own. A redirection first: `2>"$log" ls`. After `timeout`, `env`, `nice` and the like, a `$` in any argument: `timeout 60 uv run pytest "$f"`, `timeout 5 awk '{print $1}' f`, `timeout 600 just check-kit > "$S/log"`. The pattern-reviewer rates it a blocker, the others a major. No such command is in `test_allowed`. | probed |
| 38 | major, regression | `bash_guard.py:877`, `:904` | Two more checks of 25 match text rather than programs. `xargs` with the word git anywhere after it: `git ls-files \| xargs grep -l git`, and the commit `git commit -m 'fix(kit): stop xargs from hiding git [P0-13]'`. The word git in any program's arguments with a `$` after it: `grep -n git "$f"`, `echo git $x`. Fix: judge only where xargs or git is the program. | probed |
| 39 | major, regression | `bash_guard.py:140` | The fix of 29 tries every tail of a short option's word. So `git log -Ssecrets -- packages`, `uv run pytest -kmask_secrets`, `rg -g'!.env' KEY` (which leaves the file out) and `git commit -am'fix(secrets): ...'` are refused as reading credentials, for reviewers too. Fix: judge the tail only for options that take a file, such as `-f`. | probed |
| 40 | major, regression | `_lib.py:762`, `:486` | The fix for `"$((1 << 2))"` counts parentheses in quotes too. After `echo "$((1 + $(grep -c '(' f)))"` everything up to the end is one command, so `cd packages; rm -rf qakit` after it passes; round 5's kit refused it. It is the effect of 28 again, in a rarer form. Fix: skip quotes and nested `$(...)` in `_arithmetic_end`, and read `$((` as arithmetic only where it ends in `))`. | probed |
| 41 | major, regression | `bash_guard.py:181` | A well-formed heredoc in `<(...)` is refused as never closed: `diff <(cat <<'EOF'⏎a⏎EOF⏎) README.md`. `_split` keeps a heredoc's text in the head inside `$(...)` but not inside `<(...)`. | probed |
| 42 | major | `test_commit_gate.py:241` | 30 again: the assertion on `-a --no-all` can't fail. The line before changes a file, so the gate refuses for the missing verify run, whatever the options are. The guard's test does prove the rule. Fix: assert the reason. | read by two reviewers |

What they have in common:
- The two certain forms: 33 and 34 come from one new freedom, a line continuation inside a word, which Claude Code doesn't write. With
  it refused again, and with 35 and 36 each a line or so, both forms would hold, as far as the fuzzing and the reviews can tell.
- 25, 37 and 38 are one problem. Whether a program is hidden is judged with `shlex`'s words, which know neither `$(...)` nor where a
  command starts, so the check both misses programs and refuses ordinary ones.
- The tests name what must be refused and hardly any everyday command that must pass. That is why 37, 38 and 39 went unseen.

For the person to decide:
- how the guard looks for a hidden program. Recommended: only in a command that contains the word `commit`, and there refuse a
  substitution or variable where a program or git's subcommand can stand. Of the 26 real commands that the check refuses, 24 don't have
  that word. What is lost is a commit whose word `commit` is itself put together from pieces, which is evasion. The other way is to
  teach the check where commands start, which is more scanner;
- whether 36, and the small effects of 34, stay blockers by the ADR's letter. Each has a one-line fix, so the rule needn't change;
- what ADR 0028 and policy.toml say about `.env.*`: the sandbox did hide `.env.probe` here, so both can say so;
- as in the earlier rounds, the fix comes as a kit patch that the person applies. None was made here. A list of everyday commands in
  `test_allowed`, such as the ones in 37 to 39, would catch the next over-refusal before the gate does.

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
the four edits of the ADR's "Blueprint change" that didn't fit.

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
- Sixth round, let through (probed; older than this diff): the verifier's `gh run view ... --jq env`, which by the security-reviewer's
  knowledge prints the environment, tokens included (not run); a reviewer's `cat docs/../secrets/key` and `cat .//secrets/key`, which the
  sandbox stops; `uv run pytest --collect-only -W error::some.module.Name`, which imports the module; `v="${v#'"'}"`, which hides what
  follows; `{git,commit,-n}`, `git c?mmit`, `git submodule foreach 'git commit ...'`, `trap 'git commit ...' EXIT` and other commits written
  to evade.
- Sixth round, over-refusals: `git commit -h`; the xargs rule also refuses `git diff --name-only | xargs git add`, which the ADR may mean.
- Sixth round: the gate takes the subject with `splitlines()`, which also splits at a vertical tab or U+2028, where git doesn't
  (`commit_gate.py:121`; probed).
- Sixth round: `COMMIT_SHORT_PICKS` (`_lib.py:985`) is unused; `WRAPPERS`, `COMMIT_LONG` and `COMMIT_SHORT` are lists in scripts, and the
  pattern for the word git stands twice in `hidden_program`; `a-continued-amend` and `--no-ve\⏎rify` don't prove the continuation rule, which
  other tests do (read).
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
  aliases and functions that do. It says that the sandbox doesn't hide `.env.*` files, as does the comment at `policy.toml:102`, but it hid
  `.env.probe` in this session.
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

For the person to decide; no Phase 1 task file was changed. Written in the first round; PRs #29 to #39 touch no Phase 1 task file.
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
