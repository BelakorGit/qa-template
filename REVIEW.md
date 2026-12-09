# Review instructions
## Severity
- Blocker: wrong behaviour, a broken blueprint rule (cite the section), a leaked secret,
  or a test that cannot fail.
- Major: an edge case the acceptance checks name but no test covers, a swallowed error,
  or a test that asserts too little.
- Minor: anything else worth a note.
## Do not report
- Style, formatting, lint and types: ruff, pyright and CI own them.
- Cases that no acceptance check or blueprint rule asks for.
## Always check
- Each acceptance check has a test that fails without the change.
- New code sits in the layer and home that sections 5, 6 and 8 give it.
- Every claim about behaviour cites a file and line.
## Plans
- A plan names every file it will touch, inside the task's `files`, and the library
  versions it relies on; anything the task doesn't need is a major.
