---
status: accepted            # proposed | accepted | superseded by NNNN
date: 2026-12-26
deciders: [BelakorGit]
---
# 0027 Gitleaks is a pinned binary that a small script installs and runs

## Context
§7 and §22 want Gitleaks in the prek hooks and in CI. They don't say where it comes from, who decides its rules, or what
exactly it reads.

Gitleaks is a Go program with no official PyPI or npm package, so neither `uv.lock` nor `package-lock.json` can pin it.
Coding agents commit inside a sandbox that can reach PyPI and GitHub but not Go's download site, and that can write to
the repository but to few other folders.

Its usual pre-commit mode, `gitleaks git --staged`, can be silenced without a reviewed change. Read in the source of
8.30.1 (2026-03-21), and tried with that version and git 2.53.0 on 2026-12-26:
- **It scans the output of `git diff`,** and git attributes can hide a file's text there. They come from
  `.gitattributes`, `.git/info/attributes`, the file named by `core.attributesFile`, and `$XDG_CONFIG_HOME/git/attributes`.
  Setting `GIT_ATTR_SOURCE` covers only the first. The other three still hid a token.
- **It takes its rules from the folder it scans,** or from an environment variable, unless `--config` names a file.
- **It always reads `.gitleaksignore` from the folder it scans,** whatever `--gitleaks-ignore-path` says.

## Options
How to install it:
- **A script in `tools/` that downloads the release binary and checks its SHA-256.** The same version everywhere, no Go,
  and it works in the sandbox. We own the script and the list of hashes.
- **Gitleaks' own Go hook.** Least to write, but prek downloads a Go toolchain and builds it, which the sandbox blocks.
- **Its Docker hook.** Needs Docker on every machine for every commit.
- **Its system hook, with whatever `gitleaks` is on the PATH.** No download, but the version depends on the machine, and
  each person installs it by hand.

What to scan:
- **A copy of the staged files, with `gitleaks dir`.** It reads the same bytes the commit stores, so no attribute counts.
  A change to a file scans the whole file, not only the changed lines.
- **git's diff, with `gitleaks git --staged`,** as the three official hooks do. Every source of attributes would have to
  be closed one by one.

## Decision
`tools/gitleaks.py`, standard library only, holds the version and one SHA-256 per platform. `just setup` runs its
`install`, which unpacks the binary to `~/.local/share/gitleaks/<version>/` and writes a config beside it that only
extends the built-in rules. The sandbox can read that folder but not write it.

The hook runs `tools/gitleaks.py staged`. It copies every added or changed file from the index to a temporary folder,
under its path in the repository, and runs `gitleaks dir` on it, always with that config. The copy sits one level below
the folder Gitleaks scans, so a staged `.gitleaks.toml` or `.gitleaksignore` is only a file to scan. `gitleaks:allow`
comments don't count. If the binary is missing or a file can't be copied, the commit fails.

Every run first checks what it is about to use: the release archive, kept beside the binary, against the pinned SHA-256,
the binary against the one in that archive, and the rules folder against its exact content. It refuses on a mismatch.

## Consequences
- Easier: every machine scans with the same version and rules, and the scan sees what the commit stores. No attributes
  file or Gitleaks file changes that.
- Harder: there is no way to allow a false positive. The first one needs a reviewed change to `tools/gitleaks.py`.
- Harder: an old secret in a file blocks the next change to that file, whichever line it is on.
- An update means a new version and six new hashes from the release's checksums file. Renovate doesn't see it.
- The script and `.pre-commit-config.yaml` are now part of the gate. An edit asks a person, the security reviewer sees
  it, and the sandbox refuses other writes to them.
- The runner image (P0-09) and CI (P0-12) must run the script's `install`.
- Limit: the scan runs in a pre-commit hook, and a hook can be skipped. The guards refuse the ways we know to coding
  agents, but not to a person, and git runs no pre-commit hook for `cherry-pick`, `revert`, `am` or `commit-tree`. So CI
  scans the whole history too (P0-12).
- Limit: the hook trusts the project's `.venv`, where prek and Python live and which a sandboxed command can write. The
  scan in CI (P0-12) is the backstop.
- Limit: the default rules skip some paths, such as `package-lock.json`, images and `node_modules/`, and `gitleaks dir`
  skips files whose first bytes look like a PDF, an archive or a program.
- Watch: Gitleaks calls itself feature complete and gets only security patches. Its author now works on Betterleaks.
  Look at the choice again if a new kind of token goes undetected.

## Blueprint change
§0, "Setup in six steps", step 3: replace "installs the pre-commit hooks" with "installs Gitleaks and the pre-commit
hooks".

§5, the repository layout. Replace:

> └── tools/                        # [std] report publishing, data janitor, scaffolding, ai_sync renderers

with:

> └── tools/                        # [core] gitleaks.py (ADR 0027); [std] report publishing, data janitor, scaffolding, ai_sync renderers

§22, the list of decisions: add ADR 0027, "Gitleaks is a pinned binary that a small script installs and runs".

## Amendment, 2026-12-28 (P0-12)
**`tools/gitleaks.py history` scans every commit,** and the `check` workflow runs it through `just scan-history`. It
checks the install as `staged` does and uses the same rules and flags. It makes a mirror clone in a temporary folder and
runs `gitleaks git` there, with these options for `git log`:
`--all --full-history --text --no-textconv --diff-merges=separate`.

**Why these.**
- `--text` and `--no-textconv` make git show every file's text, whichever attributes file or text converter says
  otherwise. `GIT_ATTR_SOURCE` would cover only the tracked `.gitattributes`.
- `--diff-merges=separate` also shows what only a merge commit changed. A plain `git log -p` leaves that out.
- A mirror has no files checked out, so Gitleaks finds no `.gitleaksignore` or `.gitleaks.toml` of the repository in it.
- `GIT_NO_REPLACE_OBJECTS=1` keeps `git replace` from swapping a file's content, as in the staged scan.
- `GIT_CONFIG_GLOBAL` set to the null device and `GIT_CONFIG_NOSYSTEM=1` keep the machine's git settings out of the
  scan. With `color.ui=always`, Gitleaks can't parse git's output: it reads no commit, logs no error and exits with 0
  (tried on 2026-12-28).
- A shallow clone is refused, because its scan would pass without having read the history.
- An error in Gitleaks' own log fails the scan. When its `git log` fails, 8.30.1 logs `ERR [git] fatal: ...`, then says
  "no leaks found" and exits with 0 (tried on 2026-12-28).

**Consequences.**
- Harder: a finding in any fetched commit keeps every run red, and no later commit clears it. The scan sees a key only
  after the push, so revoke a real key first. For a commit that can't be rewritten, the way out is a reviewed exception
  in `tools/gitleaks.py`.
- Limit: the default rules skip the same paths here as in the staged scan.
