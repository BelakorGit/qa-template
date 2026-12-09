---
paths:
  - ".claude/**"
  - "CLAUDE.md"
  - "AGENTS.md"
  - "REVIEW.md"
  - "justfile"
---
# The builder kit
- Read §23 Phase 0.0 before changing the kit. A person approves every change here.
- Each hook change ships with its test in .claude/hooks/tests, and `just hooks-test` stays green.
- policy.toml is the one place for paths, patterns and reviewer rules; scripts never hard-code them.
- A change to record.schema.json updates record.py and its tests in the same commit.
- CLAUDE.md stays under 200 lines; detail belongs in a rule file or a skill.
