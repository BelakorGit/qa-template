## 4. Architecture overview

Dependencies point one way: tests use the SUT model, the SUT model uses the `qakit` kernel, and nothing below knows what sits above it. Optional plugins attach to the kernel from the side by implementing its ports.

> Diagram (architecture · 3 entry points, 3 layers, plugins, runtime targets): see the live doc at https://claude.ai/artifact/BxWDTBXro5TKWBvp4tM71v

Read it top-down. Three entry points start or write tests: the QA Console for manual testers, whichever CI vendor you keep, and coding agents with the QA pipeline. Tests talk only to the SUT model, and the kernel owns every cross-cutting concern on the way to browsers, systems under test, Allure and the team's trackers. The dashed column is optional: delete any plugin folder, including three of the four CI plugins, and the layers above keep working.

| Layer | Owns | Must never |
| --- | --- | --- |
| `tests/` | Scenarios and assertions | Import Playwright launchers, HTTP clients or cloud SDKs |
| `packages/sut` | Pages, components, flows, API services, models and factories, per app | Assert business outcomes or know about CI |
| `packages/qakit` | Config, plugin registry, ports, adapters, reporting, evidence, CLI | Import a plugin, a cloud SDK or an AI library |
| `plugins/*` | One capability each, behind kernel ports and hooks | Import another plugin |
| `plugins/ci-*` | One CI vendor each: its pipeline files, CI metadata, native check and summary reporting | Hold lane logic, which lives in run profiles and qakit |
| `apps/qa-console` | Run profiles, the live run view, failure review and bug filing for manual QA | Run anything except a reviewed run profile, or reach a tracker except through the IssueTracker port |
