---
paths:
  - "plugins/**"
---
# Plugins (plugins/*)
- Read §6 and the plugin's own section before changing a plugin.
- A plugin registers only through entry points (`pytest11`, `qakit.plugins`), owns its
  settings class and prefix, ships a health check, and imports only `qakit.api` and itself.
- Removal test: delete the folder, run `uv sync --all-packages`, and `just check` stays green.
  No file outside the folder may name the plugin.
