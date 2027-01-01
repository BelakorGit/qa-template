---
status: accepted            # proposed | accepted | superseded by NNNN
date: 2026-12-31
deciders: [BelakorGit]
---
# 0028 The Bash guard reads for certain where it must, and catches mistakes elsewhere

## Context
§23 lists what the Bash guard refuses (`bash_guard.py`: no force push, no `--no-verify`, no shell writes to guardrail
files, reviewers get read-only commands only) and says tool limits are enforced, not requested. The guard reads shell
text with its own scanner. In three rounds, the phase 0 gate found shell syntax that the scanner misread: comments,
`$'...'`, brace expansion, variables, `<<` in arithmetic, a `)` in a heredoc inside `$(...)`. Two of the fixes caused
regressions of their own (findings 18 and 20). REVIEW.md counts a broken blueprint rule as a blocker, so each new
spelling blocked the gate again. A scanner that knows less than bash's grammar can't make that list complete.

Claude Code's docs (read on 2027-01-01, code.claude.com/docs/en/sandboxing) say Bash sandboxing isn't a security
boundary. In auto mode, Claude can rerun a command that the sandbox blocked outside it, and the classifier may approve
that without asking, unless `sandbox.allowUnsandboxedCommands` is false. pyproject.toml, which defines green, wasn't in
`denyWrite`, because `uv add` changes it.

## Options
- **Keep extending the scanner.** Each round closes the spellings it found and leaves others, and each fix can open a
  new gap.
- **Refuse everything the guard can't read for certain, for everyone.** Complete, but the main session needs `$(...)`,
  variables, loops and heredocs, so many ordinary commands would be refused.
- **Call the guard a mistake-catcher everywhere, with the sandbox as the boundary.** The sandbox can't tell agents
  apart, so a reviewer could write product code, and it doesn't see what a commit takes.
- **Read for certain where a refusal costs little, catch mistakes elsewhere.** The person chose this on 2026-12-31.

## Decision
- **Reviewers and the verifier** run only commands in a plain form: one line of words, text in single quotes or in
  double quotes without `$`, backquotes or backslashes, joined by `|`, `&&`, `||` or `;`, no redirection but `2>&1` or
  one to `/dev/null`, no unquoted `*`, `?` or `[`, and no `~` where the shell would put in a home folder. The words
  the guard judges are then the words each program gets: it compares the program's name and git's subcommand with its
  list as whole words, so neither an assignment such as `ls=1 rm` nor `git diff'tool'` matches, and its checks of
  options that write or run a program (`sort -o`, `git diff --output`, pytest's `--junitxml`, `@file` or `-p`, `gh run
  view --web`) see what runs. `find` isn't on the list: in Claude Code's shell it can be bfs, whose `-rm` deletes, and
  Glob finds files. Anything else is refused with one message.
- **`git commit`** has one form: `git commit` and a space at the very start of the command, then only the options a
  commit needs, spelled out: `-m`/`--message`, `-a`/`--all`, `-s`/`--signoff`, `-q`/`--quiet`, `--author` and
  `--trailer`, alone or as a group such as `-am`. Each message is in single quotes, in double quotes with no unescaped
  `$` or backquote, or written as `"$(cat <<'EOF' ... EOF)"`, whose heredoc is read line by line as bash reads it;
  there is no `~` that bash would turn into a folder, and nothing else in the command. Both hooks read the command as
  written with the same two functions, `commit_form` and `read_commit` in `_lib.py`. A program or git's subcommand
  given by a variable, `$(...)`, backquotes, `"$@"`, xargs or an alias is refused, so no commit runs past the gate's
  hook, which sees only `git commit` as written. A test runs the commit forms and the reviewers' commands through bash
  and compares the words each program gets, and runs each commit form through both hooks.
- **Everywhere else** the guard catches mistakes in the commands it can read. It follows a `cd`, the variables the
  command sets, braces and substitutions where it can, and refuses a write it can't place. It takes `#` for a comment
  where a word starts: at the start, after a blank, or after `;`, `&`, `|` or `(`. Bash differs inside `[[ ... ]]`,
  after a `$'...'` with an escaped quote and after a subshell's `)`, where the guard may misread the rest of the line.
  It reads a heredoc as bash does (checked with bash 5.2): its delimiter a plain name, alone or in quotes, the lines
  of an unquoted one joined where they end in a backslash, and the `$(...)` and backquotes in its text run as
  commands. It refuses a heredoc it can't read that way: one that never closes, one with another delimiter, such as
  `\EOF`, and one inside `$(...)` with a line that starts with its delimiter and holds a `)`, such as `EOF)`, where
  bash 5.2 ends it too. It refuses a command that names a `.env` file or `secrets/`, also inside a short option, as in
  `grep -f.env.local`. It doesn't promise to catch a command written to get past it, nor one that syntax it misreads
  hides. The boundary is the sandbox, with the guardrail files that exist, the root's pyproject.toml and each core
  package's (`packages/*`) in `denyWrite`, the deny rules on `.env` and `secrets/` for reads, and
  `allowUnsandboxedCommands` false; the ruleset on main, which refuses force pushes and deletions and wants a pull
  request with code-owner review and the `builder-kit` check; CI, the gate of record; and the person who merges.
- **`uv add` and `uv remove`** write pyproject.toml, so the guard refuses them and the person runs them in a normal
  terminal.

## Consequences
- Easier: a reviewer's command is plain or refused, with one message that says what to do. The commit form is the one
  Claude Code already writes. A review can judge the guard against a promise it can keep.
- Harder: reviewers can't use `$(...)`, variables, braces, comments, patterns or `find`; they read files with Read and
  search with Grep or Glob. A commit takes only the options it lists, and a message with `$` or backquotes goes in
  single quotes or a heredoc. A program runs by its name, not through a variable. Dependencies change only by a
  person's hand. No command leaves the sandbox: one that needs another folder or host fails until a person allows it
  in the settings. A new core package's pyproject.toml joins `denyWrite` in the same change. A plugin's stays out, so
  deleting a plugin's folder still needs no other edit (§6); for it the guard and the edit guard remain.
- Not covered: the sandbox isn't a security boundary. A command can still plant a script that runs outside it later,
  for example in `.venv/bin`, which the hooks and the person run, or a script the agent writes and then runs, whose
  `git commit` the gate's hook doesn't see. Aliases and functions from the person's own shell setup, which Claude
  Code's shell loads, are out of the guard's sight too. What stops an agent set on cheating is CI and the person's
  review of each pull request. A command that doesn't name a secret file can read it, as `rg -uuu` or `grep -r` do:
  the sandbox hides `.env` and `secrets/` from it through the `Read` deny rules, which reach sandboxed commands, but
  not a `.env.*` file, as their pattern doesn't hold for the sandbox on Linux, so secrets go in `.env` (§7). In the
  devcontainer the sandbox doesn't start, as the image installs no bubblewrap, so commands there run unsandboxed;
  `sandbox.failIfUnavailable` would stop Claude Code from starting there, so it stays off until the image can run the
  sandbox.
- How a finding is rated. In the two forms read for certain, a reviewer's plain command and `git commit`, any command
  whose words bash reads otherwise than the guard, or that the list lets do more than it says, is a blocker. In the
  main session, a command that gets past the guard because it misreads shell syntax, such as a `#` in `[[ $x =~
  (#[0-9]+) ]]`, `$'can\'t #12'` or a `$(...)` before `--hard` in `git reset`, is a minor note, whether or not another
  layer stops it. The person accepted that on 2027-01-01, after five rounds in which each scanner fix let something
  else through: such a command could reset or clean uncommitted work, remove untracked files, or read a `.env.*` file
  other than `.env`. A regression is still a blocker or major: a command that the kit before the change refused and
  the new kit lets through, or an ordinary command that the kit before let through and the new kit refuses. It is
  fixed in the round that finds it.

## Blueprint change
§23, the hooks table, the row for `PreToolUse` (Bash). Replace its "What it does":

> Parses the command: no force push or push to `main`, no `--no-verify`, no `reset --hard` or broad `rm`, no `pip`,
> `curl` or `wget`, no reads of `.env` files or `secrets/`, no shell writes to guardrail or task files, including
> through code run by python, a shell or another interpreter, and no `git apply` or `patch`; quoted text and heredocs
> stay with the command that owns them, and a heredoc that is only data isn't read as commands; reviewers get
> read-only commands only

with:

> Parses the command: no force push or push to `main`, no `--no-verify`, no `reset --hard` or broad `rm`, no `pip`,
> `curl`, `wget`, `uv add` or `uv remove`, no command that names a `.env` file or `secrets/`, no shell writes to
> guardrail or task files or a folder that holds them, including through code run by python, a shell or another
> interpreter, and no `git apply` or `patch`. It follows a `cd`, the command's own variables, braces and
> substitutions, and refuses a write it can't place and a heredoc it can't read as bash does: one that never closes,
> one with a delimiter other than a plain name, and one with a line such as `EOF)` inside `$(...)`. Reviewers and the
> verifier get only commands it reads for certain, and `git commit` runs only in the one form both hooks read the same
> way, with the options it lists and no program given by a variable (ADR 0028). Elsewhere it catches mistakes, not
> evasion: the sandbox, the ruleset on main, CI and the person's merge are the boundary

§23, "Tool limits are enforced, not requested": after "gives reviewers read-only commands only", add ", in a plain
form it reads for certain (ADR 0028)".

§23, the settings sample: add `"allowUnsandboxedCommands": false` after `"enabled": true`; add `pyproject.toml` and
each core package's `pyproject.toml` to `denyWrite`; take `"Bash(uv add *)"` and `"Bash(uv remove *)"` out of `ask`,
as the guard refuses both.

§23, the first point after the settings sample. Replace "Shell commands write only inside the project and the uv
cache, reach only the package index and GitHub, and can't write guardrail files at all" with: "Shell commands write
only inside the project and the uv cache, reach only the package index and GitHub, and can't write the guardrail files
that exist, as `denyWrite` lists only those, or the root's or a core package's pyproject.toml. No command leaves the
sandbox: with unsandboxed retries allowed, auto mode's classifier could approve one. `uv add` and `uv remove` change
pyproject.toml, so a person runs them in a normal terminal. Bash sandboxing isn't a security boundary, as Claude
Code's docs say; it stops mistakes, and each pull request is where a person sees everything". The rest of the point
stays.

§23, the sandbox's platforms: after "run Claude in WSL2 or the devcontainer", add "; the devcontainer's image has no
bubblewrap yet, so there too commands run unsandboxed".

§23, the CLAUDE.md sample: "uv add and uv remove need a person, who runs them in a normal terminal; new dependencies
follow the cooldown in section 22".

§23, the table "Where each kind of blueprint rule is enforced while the template is built", the row "Process rules":
replace "the ask rules on `uv add` and `git push`" with "the guard's refusal of `uv add`, the ask rule on `git push`".

§23, the risk table, "The agent editing its own guardrails": add "and the ruleset on main".

§22, the list of decisions: add ADR 0028, "The Bash guard reads for certain where it must, and catches mistakes
elsewhere".

Amended on 2027-01-01, after the fourth round of the phase 0 gate found that the plain form still let patterns
through, that the list matched names by their first letters, that the commit was read after lines were joined and its
options by two loops, and that `#` was taken for a comment where bash doesn't. The person chose to narrow the two forms
and the comment rule rather than teach the scanner more of bash. Checking the forms against bash then found the
heredocs bash 5.2 ends early, and a `~` in a commit.

Amended again on 2027-01-01, after the fifth round found that the gate still read a commit after joining lines, that
git reads negated and shortened commit options otherwise than the gate did, that a commit through a variable's unknown
value, xargs or a function never reached the gate, that `find` can be bfs, and that the scanner misread other syntax
in the main session. The person chose to list a commit's options, to take `find` from the reviewers, and to rate the
main session's misreadings as minors, fixing only regressions.
