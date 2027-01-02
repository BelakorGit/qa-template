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
  options that write or run a program (`sort -o`, `git diff --output`, pytest's `--junitxml`, `@file` or `-p`,
  `gh run view --web`) see what runs, and those that print the environment: gh's `--jq` and `--template`, also as a
  letter in a group of short options, which the guard reads as gh does, from the group's start to the first letter
  that takes a value in that subcommand, and a `$` in pytest's arguments, which pytest expands itself, as in
  `--rootdir`. No path they name may lead into `/proc` or `/dev/fd`, which hold each process's environment, however it
  is spelled: the guard also checks the path as the machine resolves it, so a link such as `/dev/stdin` counts, as the
  person chose on 2027-01-02. An empty word anywhere in the command, such as `''`, is refused with a message that says
  so, as bash passes it on and no entry on the list names it. `find` isn't on the list: in Claude Code's shell it can
  be bfs, whose `-rm` deletes, and Glob finds files. Nor is `cd`: after one, `python3 .claude/hooks/checks.py` runs
  another file of that name, and git reads another repository's config, which can name a program. Anything else is
  refused with one message.
- **`git commit`** has one form: `git commit` and a space at the very start of the command, then only the options a
  commit needs, spelled out: `-m`/`--message`, `-a`/`--all`, `-s`/`--signoff`, `-q`/`--quiet`, `--author` and
  `--trailer`, alone or as a group such as `-am`. Each message is in single quotes, in double quotes with no unescaped
  `$` or backquote, or written as `"$(cat <<'EOF' ... EOF)"`, whose heredoc is read line by line as bash reads it;
  there is no `~` that bash would turn into a folder, and nothing else in the command. The message's first paragraph,
  from which git takes the subject, is one line. The gate takes for blanks only what git does, spaces, tabs, carriage
  returns and newlines, so a line of a no-break space, a vertical tab, a form feed or U+2028 doesn't end that
  paragraph, and one of them after the task's id stays in the subject. Both hooks read the command as written with the
  same two functions, `commit_form` and `read_commit` in `_lib.py`. The gate's hook sees only `git commit` as written,
  so a word the guard can't read, a variable, `$(...)` or backquotes, is refused where git's name stands before the
  word commit, with only git's own options between, as the guard lists them: where a program stands, at a command's
  start or after an assignment, a redirection, `!`, a keyword such as `then` or `do`, `{`, `(`, `time` and its
  options, `nohup`, a function's `name()` or `function name`, or a case pattern, also in a substitution's code, as in
  `$GIT commit` or `then $GIT commit`, and right after git, as in `git $opts commit`. So is `git-commit` run by its
  path where a program stands. A commit hidden any other way, as after a wrapper such as `env` or `timeout`, through a
  subcommand in a variable (`c=commit; git $c`), xargs, an alias or `git "$@"` in a function, is a minor, also where
  an earlier kit refused it, and so is a push, reset, clean or merge hidden from the guard. The person chose on
  2027-01-02 that the main session doesn't have to stop every hidden commit, after the seventh round found, for the
  fourth time, that closing some forms left or opened others, and after the eighth the same for the other subcommands:
  the ruleset protects main, though a task branch could be overwritten or uncommitted work lost. CI and the person's
  merge see what such a commit holds. A line continuation inside a word of the commit, or right after a redirection's
  target, is refused, as the person chose then too, and the command loses only the blanks bash skips, spaces, tabs and
  newlines, at its ends. A test runs the commit forms and the reviewers' commands through bash and compares the words
  each program gets, and runs each commit form through both hooks.
- **Everywhere else** the guard catches mistakes in the commands it can read. It follows a `cd`, the variables the
  command sets, braces and substitutions where it can, and refuses a write it can't place. It takes `#` for a comment
  where a word starts: at the start, after a blank, or after `;`, `&`, `|` or `(`. Bash differs inside `[[ ... ]]`,
  after a `$'...'` with an escaped quote and after a subshell's `)`, where the guard may misread the rest of the line.
  It reads a heredoc as bash does (checked with bash 5.2): its delimiter a plain name, alone or in quotes, the lines
  of an unquoted one joined where they end in a backslash, and the `$(...)` and backquotes in its text run as
  commands. It refuses a heredoc it can't read that way: one that never closes, one with another delimiter, such as
  `\EOF`, and one inside `$(...)`, `<(...)` or `>(...)` with a line that starts with its delimiter and holds a `)`,
  such as `EOF)`, where bash 5.2 ends it too. It refuses a command that names a `.env` file, `secrets/` or a process's
  files under `/proc`: `/proc` itself and what is under `self`, `thread-self`, a process's number, a variable or a
  glob, as in `/proc/self/environ` or `/proc/*/environ`, and `/dev/fd`, which is `/proc/self/fd`, but not `/proc/net`
  or `/proc/sys`, nor a pattern of find's, as after `-path` or `-name`. It reads such a name also as the value after a
  run of short options, as in `grep -i3f.env.local`, but not as a search's text joined to its option, by each
  program's own letters: pytest's `-k`, the `-e` of grep, rg and sed, the `-S` and `-G` of git's log, diff and show,
  and git grep's `-e`; a search's text in a word of its own is read like any word. It reads the name in a glob, such
  as `*.env.local` or `secret*/key`, where `secret` counts with a glob only before a slash, so `rg 'secrets?'` passes,
  and in rg's `-g`, `--glob` and `--iglob`, with the leading `*`, `?` or `**/` taken off, as rg matches hidden files
  with them, though not in one that starts with `!`, which leaves files out. It joins a path to the project's folder
  and works out its `.`, `..` and doubled slashes part by part, as the kernel does, with `/dev/fd` as the link to
  `/proc/self/fd` that it is, so `$PWD/`, `$(pwd)/`, `~+/`, `$CLAUDE_PROJECT_DIR/`, a `..` and a doubled slash hide
  nothing, as in `/dev//fd/../environ`. A colon with a blank after it doesn't end a path, so a message such as
  `secrets: mask them` names no file. It reads a redirection between git and its subcommand, as in
  `git 2>/dev/null commit`, and takes `git -C $(git rev-parse --show-toplevel)` from the project's folder for that
  folder, in git's own calls only, so that the folder assigned before another program hides nothing. It doesn't
  promise to catch a command written to get past it, nor one that syntax it misreads hides. The boundary is the
  sandbox, with the guardrail files that exist, the root's pyproject.toml and each core package's (`packages/*`) in
  `denyWrite`, the deny rules on `.env`, `.env.*` and `secrets/` at the project's root for reads, which the sandbox
  applies to every command, and `allowUnsandboxedCommands` false; the ruleset on main, which refuses force pushes and
  deletions and wants a pull request with code-owner review and the `builder-kit` check; CI, the gate of record; and
  the person who merges.
- **`uv add` and `uv remove`** write pyproject.toml, so the guard refuses them and the person runs them in a normal
  terminal.

## Consequences
- Easier: a reviewer's command is plain or refused, with one message that says what to do. The commit form is the one
  Claude Code already writes. A review can judge the guard against a promise it can keep.
- Harder: reviewers can't use `$(...)`, variables, braces, comments, patterns, `find`, `cd` or `/proc`; they read
  files with Read and search with Grep or Glob. A search for a credential file's name joins its text to the option, as
  in `git log -Ssecrets`. A commit takes only the options it lists, and a message with `$` or backquotes goes in
  single quotes or a heredoc. git runs by its name where it commits, not through a variable. Dependencies change only
  by a person's hand. No command leaves the sandbox: one that needs another folder or host fails until a person allows
  it in the settings. A new core package's pyproject.toml joins `denyWrite` in the same change. A plugin's stays out,
  so deleting a plugin's folder still needs no other edit (§6); for it the guard and the edit guard remain.
- Not covered: the sandbox isn't a security boundary. A command can still plant a script that runs outside it later,
  for example in `.venv/bin`, which the hooks and the person run, or a script the agent writes and then runs, whose
  `git commit` the gate's hook doesn't see. Aliases and functions from the person's own shell setup, which Claude
  Code's shell loads, are out of the guard's sight too, and so are a commit, a force push or a hard reset run through
  a variable in other ways than the one refused, such as `$GIT push --force` or `env $GIT commit`, and a redirection
  to a process substitution between git and its subcommand, as in `git 2> >(cat) commit`; the ruleset on main refuses
  force pushes there. What stops an agent set on cheating is CI and the person's review of each pull request. A
  command that doesn't name a secret file, as `rg -uuu` or `grep -r` don't, still can't read one: the sandbox hides
  `.env`, the `.env.*` files and `secrets/` at the project's root from it through the `Read` deny rules, which reach
  sandboxed commands and name no other folder; in the sixth round, `rg -uuu` listed neither a `.env.probe` nor a
  `secrets/probe.txt` (this record said before that `.env.*` files stayed readable). In the devcontainer the sandbox
  doesn't start, as the image installs no bubblewrap, so commands there run unsandboxed; `sandbox.failIfUnavailable`
  would stop Claude Code from starting there, so it stays off until the image can run the sandbox.
- How a finding is rated. In the two forms read for certain, a reviewer's plain command and `git commit`, any command
  whose words bash reads otherwise than the guard, or that the list lets do more than it says, is a blocker. In the
  main session, a command that gets past the guard because it misreads shell syntax, such as a `#` in
  `[[ $x =~ (#[0-9]+) ]]`, `$'can\'t #12'` or a `$(...)` before `--hard` in `git reset`, is a minor note, whether or
  not another layer stops it. The person accepted that on 2027-01-01, after five rounds in which each scanner fix let
  something else through: such a command could reset or clean uncommitted work or remove untracked files (a `.env.*`
  file, named then too, the sandbox hides, as the sixth round found). A regression is still a blocker or major: a
  command that the kit before the change refused and the new kit lets through, or an ordinary command that the kit
  before let through and the new kit refuses. It is fixed in the round that finds it. A commit, push, reset, clean or
  merge hidden from the guard in the main session, one whose program or subcommand it can't read, is a minor, a
  regression too, as the person chose on 2027-01-02, for commits after the seventh round and for the others after the
  eighth, unless it is the form refused above.

## Blueprint change
§23, the hooks table, the row for `PreToolUse` (Bash). Replace its "What it does":

> Parses the command: no force push or push to `main`, no `--no-verify`, no `reset --hard` or broad `rm`, no `pip`,
> `curl` or `wget`, no reads of `.env` files or `secrets/`, no shell writes to guardrail or task files, including
> through code run by python, a shell or another interpreter, and no `git apply` or `patch`; quoted text and heredocs
> stay with the command that owns them, and a heredoc that is only data isn't read as commands; reviewers get
> read-only commands only

with:

> Parses the command: no force push or push to `main`, no `--no-verify`, no `reset --hard` or broad `rm`, no `pip`,
> `curl`, `wget`, `uv add` or `uv remove`, no command that names a `.env` file, `secrets/` or a process's files under
> `/proc`, no shell writes to guardrail or task files or a folder that holds them, including through code run by
> python, a shell or another interpreter, and no `git apply` or `patch`. It follows a `cd`, the command's own
> variables, braces and substitutions, and refuses a write it can't place and a heredoc it can't read as bash does:
> one that never closes, one with a delimiter other than a plain name, and one with a line such as `EOF)` inside
> `$(...)`, `<(...)` or `>(...)`. Reviewers and the verifier get only commands it reads for certain, with no path into
> `/proc` or `/dev/fd`, and `git commit` runs only in the one form both hooks read the same way, with the options it
> lists, a subject on one line, no line continuation inside a word and no variable or substitution where git's name
> stands before `commit` (ADR 0028). Elsewhere it catches mistakes, not evasion: the sandbox, the ruleset on main, CI
> and the person's merge are the boundary

§23, "Tool limits are enforced, not requested": after "gives reviewers read-only commands only", add ", in a plain
form it reads for certain (ADR 0028)".

§23, the settings sample: add `"allowUnsandboxedCommands": false` after `"enabled": true`; add `pyproject.toml` and
each core package's `pyproject.toml` to `denyWrite`; take `"Bash(uv add *)"` and `"Bash(uv remove *)"` out of `ask`,
as the guard refuses both.

§23, the first point after the settings sample. Replace "Shell commands write only inside the project and the uv
cache, reach only the package index and GitHub, and can't write guardrail files at all; file edits to those files ask
a person." with: "Shell commands write only inside the project and the uv cache, reach only the package index and
GitHub, and can't write the guardrail files that exist, as `denyWrite` lists only those, or the root's or a core
package's pyproject.toml; file edits to those files ask a person. No command leaves the sandbox: with unsandboxed
retries allowed, auto mode's classifier could approve one. `uv add` and `uv remove` change pyproject.toml, so a person
runs them in a normal terminal. Bash sandboxing isn't a security boundary, as Claude Code's docs say; it stops
mistakes, and each pull request is where a person sees everything." The rest of the point stays.

§23, the sandbox's platforms: after "run Claude in WSL2 or the devcontainer", add "; the devcontainer's image has no
bubblewrap yet, so there too commands run unsandboxed".

§23, the CLAUDE.md sample: "uv add and uv remove need a person, who runs them in a normal terminal; new dependencies
follow the cooldown in section 22".

§23, the table "Where each kind of blueprint rule is enforced while the template is built", the row "Process rules":
replace "the ask rules on `uv add` and `git push`" with "the guard's refusal of `uv add`, the ask rule on `git push`".

§23, the risk table, "The agent editing its own guardrails": replace "and CODEOWNERS at merge" with "and, at merge,
CODEOWNERS and the ruleset on main".

§22, the list of decisions: add ADR 0028, "The Bash guard reads for certain where it must, and catches mistakes
elsewhere", and, with ADRs 0024 to 0027 added as each of them says, replace "The first twenty-three records:" with
"The records:".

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

Amended a third time on 2027-01-01, after the sixth round found that everyday commands were refused as hiding a
program, that a commit could still run past the gate through a substitution in git's options, a function, a
redirection, `time -p`, a case pattern, xargs with git's path or an alias for git's path, that a line continuation
inside a commit's word changed what git got, and that the sandbox hides `.env.*` files too, which this record had
denied. The person chose to look for a hidden program only in a command that holds the word commit, and to refuse a
line continuation inside a commit's word or after a redirection's target.

Amended a fourth time on 2027-01-02, after the seventh round found commits still hidden from the guard through a
second wrapper, grouped options, `((`, a quoted `(`, an alias set from `$(...)` or `git-commit` by its path, and
ordinary commands refused as hiding one. The person chose that the main session doesn't have to stop every hidden
commit: only a variable or substitution where git's name stands before `commit` is refused, with `git-commit` by its
path and a redirection between git and its subcommand, and the rest is a minor. The round also took `cd` off the
reviewers' list, refused an empty word anywhere in their commands, a process's files under `/proc` and more ways to
name a credential file, and made the gate's subject git's first paragraph, which has to be one line. The third
amendment had also refused gh's `--jq` and `--template` for the verifier, which it didn't say.

Amended a fifth time on 2027-01-02, after the eighth round found that gh's letters and a search's letters were read
alike in every program and subcommand, that the environment was still readable through other spellings of `/proc`,
through `/dev/fd` and through pytest's `--rootdir`, that the gate took more characters for blanks than git, that the
globs for credential files and the rule on `/proc` refused ordinary commands, that the check for a hidden commit
looked at arguments and split a variable's default at its space, and that an assignment of the project's folder hid
the program after it. The person chose that a push, reset, clean or merge hidden from the guard is a minor, as a
hidden commit is; that reviewers and the verifier may name no path into `/proc` or `/dev/fd`, while the main session
is refused only a process's files; and that the refused form is looked for only where a program can stand or right
after git, with git's own options listed. The round also named the empty word in the reviewers' refusal, moved the
one-line subject and git's blanks into the Decision, stopped taking a colon before a blank for the end of a path,
worked out paths part by part, as `/dev//fd/..` still led to `/proc/self` when a text's normpath had worked it out,
and read the code in backquotes as code when it starts with two parentheses, which only `$((` makes arithmetic.
