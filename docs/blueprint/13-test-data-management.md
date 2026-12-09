## 13. Test data management

Every test creates the data it needs through factories and APIs, tags it with the run ID, and deletes it in reverse order on teardown. Shared fixtures hold only read-only reference data.

| Data kind | Source | Lifetime | Example |
| --- | --- | --- | --- |
| Entities a test owns | polyfactory factories built from the pydantic models, created through service objects | One test, cleaned on teardown | A product, an order, a user |
| Complex aggregates | Builders over factories | One test | A customer with three orders in mixed states |
| Reference data | Versioned JSON or CSV in `sut/<app>/data/`, IDs per environment in `config/envs/*.toml` | Read-only, permanent | Countries, tax rates, catalog categories |
| Accounts | Pool per role, one account per xdist worker, passwords as `secret://` references | Permanent, never mutated by tests | `admin`, `buyer`, `support` |
| Edge-case inputs | Hypothesis strategies, boundary tables from the QA pipeline | Generated per run | Unicode names, limits |
| Realistic synthetic sets | `ai-core` generates them offline into versioned files | Reviewed, then permanent | Product descriptions, addresses |

**Rules**

- **Unique and traceable.** Every created name carries `qa-<run_id>-<worker>-<n>`, so parallel workers never collide and leftovers are easy to find.
- **Clean up in reverse.** Each creation registers its deleter with the `cleanup` fixture (Unit of Work). Teardown runs last-in-first-out, even after a failure; a failed cleanup is reported but never hides the test result.
- **Janitor job.** A daily job deletes anything prefixed `qa-` older than 24 hours, catching data left by crashed runs. Data made by a data recipe stays until its keep\_for time has passed (section 20).
- **Reproducible randomness.** pytest-randomly prints its seed and reseeds `random` and Faker; a session fixture seeds polyfactory from the same value, so `--randomly-seed=<seed>` replays a run exactly.
- **No production personal data, ever.** Synthetic users only; if a database snapshot is unavoidable, it is masked before use.
- **No AI in the loop at run time.** Generated data is written to files, reviewed and versioned; regression runs never call an LLM for data.

```python
@pytest.fixture
def product(shop: ShopApp, product_factory, cleanup: ResourceTracker) -> Product:
    created = shop.api.products.create(product_factory.build())
    cleanup.add(lambda: shop.api.products.delete(created.id), label=f"product {created.id}")
    return created
```
