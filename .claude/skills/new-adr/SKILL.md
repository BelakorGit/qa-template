---
name: new-adr
description: Write a numbered MADR decision record in docs/adr/. Use for any decision the blueprint doesn't cover, and always before code would differ from the blueprint.
allowed-tools: Bash(ls *)
---
Existing records:
!`ls docs/adr`

1. Take the next free number. Blueprint §22 holds ADRs 0001 to 0023, so new records start at 0024.
2. Copy docs/adr/0000-template.md to docs/adr/NNNN-<short-title>.md and fill it in: context, the
   options with their trade-offs, the decision, its consequences, and the blueprint section it
   touches.
3. Leave the status `proposed`; a person accepts it. If it changes the blueprint, write the exact
   new wording under "Blueprint change". The person edits the live doc and runs
   `just blueprint-sync`; never edit docs/blueprint/ yourself.
4. The task that needed the decision stays BLOCKED until the record is accepted.
