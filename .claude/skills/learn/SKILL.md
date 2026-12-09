---
name: learn
description: Turn a correction the person has had to make twice into one line in the right rule file, so it isn't needed a third time. Use when the person types /learn, optionally followed by the lesson.
disable-model-invocation: true
---
1. State the lesson as one rule, saying what to do rather than what happened. Start from
   "$ARGUMENTS" if the person gave it.
2. Pick its home: the .claude/rules/ file whose `paths` cover the code it's about; CLAUDE.md only if
   it applies to every task; REVIEW.md if it's about severity; a skill if it's a step in a procedure.
3. Make sure it neither repeats nor contradicts an existing line. If it changes one, replace that line.
4. Edit the file. These are guardrail files, so the person approves the edit. CLAUDE.md stays
   under 200 lines.
5. If a hook could enforce the rule instead of a sentence, say so, and propose the policy.toml
   change together with the test that proves it.
