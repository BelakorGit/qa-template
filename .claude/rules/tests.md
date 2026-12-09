---
paths:
  - "tests/**"
  - "packages/sut/**"
  - "framework_tests/**"
---
# Test and SUT code
- Read §8, §9 and §10 (and §13 for data) before writing tests or page objects.
- Locators by role, label or `data-testid`; never XPath. Wait with `expect()` or `eventually()`,
  never with sleeps. Arrange through APIs and factories; assert in tests, not in page objects.
- Every test passes alone, in random order and in parallel; data carries the run ID and is
  cleaned up by the `cleanup` fixture.
- A test's docstring says in plain words what it checks.
- From phase 5 the write-ui-test and write-api-test skills hold the full procedure.
