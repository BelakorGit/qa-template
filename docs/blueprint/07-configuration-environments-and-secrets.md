## 7. Configuration, environments and secrets

One typed `Settings` object, built once per session from layered sources, decides everything environment-specific. A missing or invalid value stops the session before the first test, with the exact variable name to set.

**Source order, highest priority first** (pydantic-settings treats the first source returned as the winner):

1. CLI options and explicit overrides (`--env staging`, `--base-url`)
2. Process environment, prefixed `QAKIT__` with `__` for nesting (`QAKIT__APPS__SHOP__BASE_URL`)
3. `.env` for local work, gitignored
4. Cloud secret store, when a cloud plugin is installed: pydantic-settings ships sources for Azure Key Vault, AWS Secrets Manager, AWS SSM Parameter Store and Google Secret Manager
5. `config/envs/<env>.toml`, then `config/base.toml`, merged deeply
6. Defaults in the models

```python
# packages/qakit/src/qakit/config/settings.py
class AppEndpoints(BaseModel):
    base_url: HttpUrl
    api_url: HttpUrl
    openapi_url: HttpUrl | None = None

class Account(BaseModel):
    username: str
    password: SecretRef              # "secret://shop-admin-password", resolved on first use

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="QAKIT__", env_nested_delimiter="__",
                                      env_file=".env", extra="ignore")
    env: Literal["local", "dev", "staging", "prod"] = "local"
    apps: dict[str, AppEndpoints]
    accounts: dict[str, Account] = {}
    allow_destructive: bool = False
    allow_load: bool = False
    allow_dast: bool = False

    @classmethod
    def settings_customise_sources(cls, settings_cls, init_settings, env_settings,
                                   dotenv_settings, file_secret_settings):
        explicit = (init_settings, env_settings, dotenv_settings)
        env = selected_env(*explicit) or "local"      # the first of these that sets env picks the file
        toml = TomlConfigSettingsSource(
            settings_cls, toml_file=["config/base.toml", f"config/envs/{env}.toml"], deep_merge=True)
        return (*explicit, *plugin_secret_sources(settings_cls), toml)     # first = highest priority
```

**Two ways to get a secret.** Flat values a plugin needs at start-up load in bulk through the pydantic-settings cloud sources. Account passwords and API keys are `secret://name` references that the `SecretStore` port resolves on first use, so a run fetches only the secrets its tests touch, from whichever cloud is installed, or from the environment when none is.

**Environments carry capability flags.** Markers are checked against them at collection, so a dangerous test cannot run in the wrong place by accident.

| Environment | Purpose | Allowed | Data policy |
| --- | --- | --- | --- |
| `local` | Authoring and debugging | Everything except load and DAST | Factories against `demo_app` or a dev stack |
| `dev` / PR preview | Fast feedback | Functional, contract, accessibility, visual | Factories, cleanup on teardown |
| `staging` | Release confidence | Everything, including load, DAST and resilience | Factories plus read-only reference data |
| `prod` | Synthetic monitoring | `prod_safe` tests only | Dedicated synthetic accounts, read-only |

**Rules**

- The environment comes from an option, the process environment or `.env`, never from TOML or a secret store: those load after the environment file is chosen, so a run would get another environment's flags. Setting it there stops the session with `QAKIT__ENV` named.
- Every secret is a `SecretStr` or `SecretRef`. A structlog processor and the Allure attachment filter mask them, plus `Authorization`, `Cookie`, `Set-Cookie` and API-key headers.
- `qakit config show` prints every effective value with the source it came from, secrets masked.
- No secret ever lives in TOML or Git. Gitleaks runs in prek and CI.
- CI authenticates to Azure, AWS and GCP through OIDC federation, so there are no long-lived cloud keys to rotate or leak.
- A test can declare `@pytest.mark.feature("new-checkout")`; a feature-flag plugin asks the SUT's flag provider and skips the test when the feature is off.
