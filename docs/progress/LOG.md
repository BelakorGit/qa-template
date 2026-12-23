# Log

One line per finished task, added in that task's own commit:
`- <date> <id> <title>: <summary>`. The commit gate checks the line is there.

- 2026-12-10 P0.0-01 Review and commit the builder kit by hand: first commit made, hooks load
- 2026-12-10 P0.0-02 Protect main on GitHub: ruleset on main, builder-kit required
- 2026-12-10 P0.0-03 Dry run of the task loop on a scratch branch: slugify through plan, red, green, review and gate
- 2026-12-23 P0-01 uv workspace root and package skeletons: root is the §6 workspace, qakit and sut are empty uv_build packages, add/delete-a-plugin sync proven
- 2026-12-23 P0-02 ruff and pyright with the section 22 rule sets: §22 ruff selection with narrow, reasoned hook ignores, tests/ruff.toml bans time.sleep (TID251), pyright strict on packages/ and plugins/, ruff 0.17.7 and pyright 1.1.414 as dev tools
