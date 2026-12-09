---
paths:
  - "packages/qakit/**"
---
# Kernel code (packages/qakit)
- Read §2, §6 and §7 in docs/blueprint/ before changing kernel code.
- The kernel imports no cloud, AI or load-testing SDK and never names a plugin; plugins reach
  it only through `qakit.api` (principles 2, 3 and 12).
- pyright strict; every public function is typed; configuration is a pydantic model.
- Kernel coverage stays at or above 90%, measured by `framework_tests/` (§22).
