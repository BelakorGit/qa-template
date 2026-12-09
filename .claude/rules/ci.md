---
paths:
  - ".github/**"
  - "plugins/ci-*/**"
---
# CI files
- Read §16 before changing a workflow or a CI plugin.
- A lane is a run profile; vendor YAML only triggers, shards and stores artifacts, and calls
  `just ci-shard` and `just ci-report`.
- Pin third-party actions by commit SHA, grant only the permissions a job uses, and set
  `persist-credentials: false` on checkout. zizmor and actionlint stay clean.
