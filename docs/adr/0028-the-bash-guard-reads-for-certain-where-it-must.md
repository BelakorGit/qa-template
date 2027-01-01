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
  options that write (`sort -o`, `git diff --output`, pytest's `--junitxml`, `@file` or `-p`) see what runs. Anything
  else is refused with one message.
- **`git commit`** has one form: `git commit` written as it is at the start, then its options, with each message in
  single quotes, in double quotes with no unescaped `$` or backquote, or as `"$(cat <<'EOF' ... EOF)"`, whose heredoc
  is read line by line as bash reads it, no `~` that bash would turn into a folder, and nothing else in the command.
  The guard and the commit gate read it with the same two functions, `commit_form` and `read_commit` in `_lib.py`, and
  git run through a variable is refused. A test runs these forms and the reviewers' commands through bash itself and
  compares the words each program gets.
- **Everywhere else** the guard catches mistakes in the commands it can read. It follows a `cd`, the variables the
  command sets, braces and substitutions where it can, and refuses a write it can't place. It takes `#` for a comment
  only where bash does, and reads a heredoc as bash 5.2 does: its delimiter a plain name, alone or in quotes, the
  lines of an unquoted one joined where they end in a backslash, and the `$(...)` and backquotes in its text run as
  commands. It refuses a heredoc it can't read that way: one that never closes, one with another delimiter, such as
  `\EOF`, and one with a line such as `EOF)`, where bash 5.2 ends a heredoc inside `$(...)` too. It doesn't promise to
  catch a command written to get past it. The boundary is the sandbox, with every guardrail, the root's pyproject.toml
  and each core package's (`packages/*`) in `denyWrite` and `allowUnsandboxedCommands` false; the ruleset on main,
  which refuses force pushes and deletions and wants a pull request with code-owner review and the `builder-kit`
  check; CI, the gate of record; and the person who merges.
- **`uv add` and `uv remove`** write pyproject.toml, so the guard refuses them and the person runs them in a normal
  terminal.

## Consequences
- Easier: a reviewer's command is plain or refused, with one message that says what to do. The commit form is the one
  Claude Code already writes. A review can judge the guard against a promise it can keep.
- Harder: reviewers can't use `$(...)`, variables, braces, comments or patterns; they read files with Read and
  search with Grep or Glob. A commit message with `$` or backquotes goes in single quotes or a heredoc.
  Dependencies change only by a person's hand. No command leaves the sandbox: one that needs another folder or host
  fails until a person allows it in the settings. A new core package's pyproject.toml joins `denyWrite` in the same
  change. A plugin's stays out, so deleting a plugin's folder still needs no other edit (§6); for it the guard and
  the edit guard remain.
- Not covered: the sandbox isn't a security boundary. A command can still plant a script that runs outside it later,
  for example in `.venv/bin`, which the hooks and the person run. What stops an agent set on cheating is CI and the
  person's review of each pull request. In the devcontainer the sandbox doesn't start, as the image installs no
  bubblewrap, so commands there run unsandboxed; `sandbox.failIfUnavailable` would stop Claude Code from starting
  there, so it stays off until the image can run the sandbox.
- A main-session command that gets past the guard is a finding when an ordinary command gets through, one a careful
  agent might write. A command built to evade the guard is a minor note unless the sandbox, the ruleset and CI miss it
  too.

## Blueprint change
§23, the hooks table, the row for `PreToolUse` (Bash). Replace its "What it does":

> Parses the command: no force push or push to `main`, no `--no-verify`, no `reset --hard` or broad `rm`, no `pip`,
> `curl` or `wget`, no reads of `.env` files or `secrets/`, no shell writes to guardrail or task files, including
> through code run by python, a shell or another interpreter, and no `git apply` or `patch`; quoted text and heredocs
> stay with the command that owns them, and a heredoc that is only data isn't read as commands; reviewers get
> read-only commands only

with:

> Parses the command: no force push or push to `main`, no `--no-verify`, no `reset --hard` or broad `rm`, no `pip`,
> `curl`, `wget`, `uv add` or `uv remove`, no reads of `.env` files or `secrets/`, no shell writes to guardrail or task
> files or a folder that holds them, including through code run by python, a shell or another interpreter, and no
> `git apply` or `patch`. It follows a `cd`, the command's own variables, braces and substitutions, and refuses a
> write it can't place and a heredoc that never closes. Reviewers and the verifier get only commands it reads for
> certain, and `git commit` only in the one form the commit gate reads the same way (ADR 0028). Elsewhere it catches
> mistakes, not evasion: the sandbox, the ruleset on main, CI and the person's merge are the boundary

§23, "Tool limits are enforced, not requested": after "gives reviewers read-only commands only", add ", in a plain form
it reads for certain (ADR 0028)".

§23, the settings sample: add `"allowUnsandboxedCommands": false` after `"enabled": true`, and add `pyproject.toml`
and each core package's `pyproject.toml` to `denyWrite`.

§23, after "Shell commands write only inside the project and the uv cache, reach only the package index and GitHub,
and can't write guardrail files at all", add: "or the root's or a core package's pyproject.toml. No command leaves the
sandbox: with unsandboxed retries allowed, auto mode's classifier could approve one. `uv add` and `uv remove` change
pyproject.toml, so a person runs them in a normal terminal. Bash sandboxing isn't a security boundary, as Claude
Code's docs say; it stops mistakes, and each pull request is where a person sees everything."

§23, the risk table, "The agent editing its own guardrails": add "and the ruleset on main".

§23, the settings sample: take `"Bash(uv add *)"` and `"Bash(uv remove *)"` out of `ask`, as the guard refuses both.
The CLAUDE.md sample: "uv add and uv remove need a person, who runs them in a normal terminal; new dependencies follow
the cooldown in section 22". The process rules row of the risk table: "the guard's refusal of `uv add`" for "the ask
rules on `uv add`".

§23, the sandbox's platforms: after "run Claude in WSL2 or the devcontainer", add "; the devcontainer's image has no
bubblewrap yet, so there too commands run unsandboxed". After "can't write guardrail files at all", read "the
guardrail files that exist", as `denyWrite` lists only those.

§22, the list of decisions: add ADR 0028, "The Bash guard reads for certain where it must, and catches mistakes
elsewhere".

Amended on 2027-01-01, after the fourth round of the phase 0 gate found that the plain form still let patterns
through, that the list matched names by their first letters, that the commit was read after lines were joined and its
options by two loops, and that `#` was taken for a comment where bash doesn't. The person chose to narrow the two forms
and the comment rule rather than teach the scanner more of bash. Checking the forms against bash then found the
heredocs bash 5.2 ends early, and a `~` in a commit.
