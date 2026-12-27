---
status: accepted            # proposed | accepted | superseded by NNNN
date: 2026-12-26
deciders: [BelakorGit]
---
# 0025 The Allure 3 command line comes from package.json and a lock file

## Context
§3 and §15 build the report with Allure Report 3, whose command line is an npm package. The blueprint doesn't say how a
project installs it: §5 lists no npm files, and §0 asks only for Git, uv and just. §22 wants pinned dependencies and a
seven-day cooldown on new releases.

`just report` and the framework's tests both run this command. Coding agents run the tests through `just verify` in a
sandbox, where the npm registry is blocked and `~/.npm` is read-only.

Measured on 2026-12-26 with npm 11.21.3 and allure 3.34.1:
- the package brings 154 others with it;
- `npx allure@3.34.1` asks the registry on each run. With `--prefer-offline` it runs from the cache, but only if the
  cache is writable;
- a copy in `node_modules/` runs through `npx --no-install allure` with no network.

## Options
- **`package.json` and `package-lock.json` in the root, installed with `npm ci`.** Every package is pinned by version
  and hash, and the command runs offline. Adds three root files, `.npmrc` included, and `just setup` needs Node and npm.
- **`npx allure@3.34.1` in the recipe.** No new files, but only the top package is pinned, the others are resolved
  again on each machine, and the tests can't run in the sandbox. It needs Node too.
- **A global `npm install -g allure`.** The version then depends on the machine, not on the repository.
- **The Node inside `.venv`** (24.19.0, which `pyright[nodejs]` brings) with any of the above. Nobody has to install
  Node, but it is there only because of a development tool, isn't on the PATH, and could go with a pyright update.

## Decision
`package.json` pins `allure` to an exact version, `package-lock.json` pins the rest, and `just setup` runs
`npm ci --ignore-scripts`. `package.json` is `private` and asks for Node 22.18 or later, which is Allure 3.34.1's own
requirement. `.npmrc` sets `engine-strict=true`, so `npm ci` refuses an older Node, and `min-release-age=7`, so a later
`npm install` keeps the cooldown. This is the only option that pins every package and works in the sandbox.

## Consequences
- Easier: everyone builds the report with the same code, and an update is a reviewed change to the lock file.
- Harder: Node 22.18 or later and npm become prerequisites. The runner image (P0-09) and CI (P0-12) need them and
  `npm ci` too.
- `node_modules/` is about 50 MB and stays out of Git.
- Watch: `min-release-age` needs npm 11.10 or later. It guards new resolutions only; `npm ci` installs what the lock
  file says.

## Blueprint change
§0, "Setup in six steps". Replace:

> 1. Install Git and uv, then add just with `uv tool install rust-just`, or open the repository in its devcontainer, which already has all three.

with:

> 1. Install Git, uv and Node 22.18 or later, then add just with `uv tool install rust-just`, or open the repository in its devcontainer, which already has all four.

and in step 3 replace "it syncs the workspace, installs Chromium" with "it syncs the workspace, installs the Allure
command line and Chromium".

§5, the repository layout. After the line `├── uv.lock  .python-version` add:

> ├── package.json  package-lock.json  .npmrc   # [core] the Allure 3 command line, pinned (ADR 0025)

§22, "Releases and updates", in the cooldown rule. Replace "for playwright-cli and the MCP servers, set by `just setup`
and in `docker/Dockerfile`" with "for playwright-cli and the MCP servers, set by `just setup` and in
`docker/Dockerfile`, and in the repository's `.npmrc` for the Allure command line".

§22, the list of decisions: add ADR 0025, "The Allure 3 command line comes from package.json and a lock file".

## Amendment, 2026-12-27 (P0-09)
**npm 11.10 or later is required.** `package.json` now asks for it under `engines`, next to Node. With the
`engine-strict=true` above, `npm ci` and `npm install` stop with `EBADENGINE` on an older npm.

**Why.** An older npm doesn't know `min-release-age` and ignores it without a word, so the cooldown of §22 looked active
where it wasn't. Measured on 2026-12-27, asking for a release that is at least 100 years old: npm 11.21.3 refuses with
`ETARGET`, npm 10.9.9 installs it. `npm config get min-release-age` prints the value on both, so reading the setting
proves nothing.

**Consequences.** Node 22 comes with npm 10.9, so its users upgrade npm or move to Node 24, whose current releases bring
npm 11.19 or later. The runner image takes Node 24.24.0 with npm 11.21.3. CI (P0-12) needs a new enough npm too.

**Blueprint change.** In the text for §0 above, step 1 reads "Node 22.18 or later with npm 11.10 or later" instead of
"Node 22.18 or later".
