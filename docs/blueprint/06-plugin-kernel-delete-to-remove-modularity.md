## 6. Plugin kernel: delete-to-remove modularity

Optional capabilities are uv workspace members that register through standard Python entry points. Deleting a folder and re-syncing removes its code, dependencies, fixtures and settings in one step, and nothing else needs editing.

**How it works**

1. **Discovery.** The root `pyproject.toml` globs `packages/*` and `plugins/*` as workspace members, plus apps/\* for the QA Console and the QA pipeline's folder by name; uv skips a listed member whose folder is gone, so deleting it needs no edit. `just sync` runs `uv sync --all-packages`; uv syncs exactly by default, so a deleted plugin is uninstalled. Tests run through `uv run --all-packages`.
2. **Registration.** A plugin declares two entry points: `pytest11` for fixtures and hooks, and `qakit.plugins` for ports, settings and health checks. Core reads them with `importlib.metadata.entry_points()` and never names a plugin.
3. **Ports.** Core defines `typing.Protocol` ports; plugins register adapters. A core fixture returns the adapter chosen in settings (`QAKIT__PROVIDERS__MESSAGE_BUS=azure`), defaulting to the only one installed.
4. **Graceful absence.** A test that asks for a missing port is skipped with "no provider for MessageBus is installed". `--strict-requires` turns that into an error for CI lanes that must have it.
5. **Own settings.** Each plugin owns a `BaseSettings` class with its own prefix (`AZURE__`); core never sees those fields. `qakit config example` writes `.env.example` from installed plugins and `qakit doctor` runs every plugin's health check.
6. **Own hooks.** Core adds pluggy hookspecs via `pytest_addhooks`: `qakit_report_ready`, `qakit_failure_evidence`, `qakit_failure_analyzed`, `qakit_run_metadata`. Notifiers, report uploaders, TMS sync and AI triage are hook implementations.
7. **Proof.** Plugins may import only `qakit.api` and their own package, checked by an AST test in `framework_tests`. A weekly CI matrix deletes each plugin in turn and runs `just check`.

```toml
# pyproject.toml (workspace root)
[project]
name = "qa-platform"
version = "0.0.0"
requires-python = ">=3.12"
dependencies = ["qakit", "sut"]

[tool.uv.workspace]
members = ["packages/*", "plugins/*", "apps/*", "qa_pipeline"]

[tool.uv.sources]
qakit = { workspace = true }
sut = { workspace = true }
```

```toml
# plugins/cloud-azure/pyproject.toml
[project]
name = "qakit-azure"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = [
    "qakit",
    "azure-identity",
    "azure-keyvault-secrets",
    "azure-servicebus",
    "azure-storage-blob",
    "azure-monitor-query",
]

[project.entry-points.pytest11]
qakit_azure = "qakit_azure.pytest_plugin"

[project.entry-points."qakit.plugins"]
azure = "qakit_azure.plugin:AzurePlugin"

[build-system]
requires = ["uv_build>=0.13.9,<0.14"]
build-backend = "uv_build"
```

```python
# packages/qakit/src/qakit/ports/messaging.py
class MessageBus(Protocol):
    def publish(self, destination: str, body: bytes, *, correlation_id: str) -> None: ...
    def wait_for(self, destination: str, match: Callable[[Message], bool],
                 *, timeout_s: float = 30) -> Message: ...

# plugins/cloud-azure/src/qakit_azure/plugin.py
class AzurePlugin(Plugin):
    name = "azure"
    settings = AzureSettings                     # reads AZURE__* variables

    def provides(self, s: AzureSettings) -> Providers:
        return {
            SecretStore: lambda: KeyVaultSecretStore(s.key_vault_url, s.credential()),
            MessageBus: lambda: ServiceBusMessageBus(s.service_bus_namespace, s.credential()),
            BlobStore: lambda: BlobStorage(s.storage_account_url, s.credential()),
        }

    def healthcheck(self, s: AzureSettings) -> None:
        s.credential().get_token("https://management.azure.com/.default")

# packages/qakit/src/qakit/pytest_plugin/ports.py
@pytest.fixture(scope="session")
def message_bus(qakit_registry: PluginRegistry) -> MessageBus:
    return qakit_registry.require(MessageBus)   # skips the test if no provider is installed
```

**Using only Azure, end to end**

1. Delete `plugins/cloud-aws/` and `plugins/cloud-gcp/`, then run `just sync`.
2. Keep `plugins/ci-azure-devops/` and delete the other three CI plugins with `.github/` and `bitbucket-pipelines.yml`. Create each pipeline from `plugins/ci-azure-devops/pipelines/` with a workload identity federation service connection. If the team tracks work in Azure DevOps, keep `tracker-azure-boards` and `tms-azure-test-plans` too.
3. Run `qakit config example`, copy the result to `.env` and fill the `AZURE__*` keys: tenant, Key Vault URL, Service Bus namespace, storage URL. Locally `az login` supplies credentials; CI uses OIDC federation, so no client secret is stored anywhere.
4. Run `just doctor`: credential, Key Vault read, Service Bus peek and Blob list must all pass.
5. Write tests against `secret_store`, `message_bus`, `blob_store` and `telemetry`. Azure-only features, such as starting an Azure Load Testing run, are plugin fixtures and CLI commands.

**What each cloud plugin provides**

| Port | Azure | AWS | GCP | Local stand-in |
| --- | --- | --- | --- | --- |
| `SecretStore` | Key Vault | Secrets Manager, SSM Parameter Store | Secret Manager | `.env`, environment |
| `BlobStore` | Blob Storage | S3 | Cloud Storage | Azurite or MinIO container |
| `MessageBus` | Service Bus, Event Hubs | SQS, SNS, EventBridge | Pub/Sub | Redpanda container, Pub/Sub emulator, moto |
| `IdentityProvider` | Entra ID tokens | Cognito, SigV4 signing | Google ID tokens | Static test tokens |
| `TelemetryQuery` | Application Insights, Log Analytics | CloudWatch Logs Insights, X-Ray | Cloud Logging, Cloud Trace | Jaeger or Tempo container |
| `LoadRunner` | Azure Load Testing (runs Locust) | Locust on ECS or EKS | Locust on GKE | Local Locust master and workers |
| `ReportHost` | Blob static website | S3 | Cloud Storage bucket | GitHub or GitLab Pages |
| Remote browsers | Playwright Workspaces (docs cover JS/TS and .NET; verify Python `connect()` first) | `browsers-grid` plugin | `browsers-grid` plugin | `playwright run-server` container |

Two rules keep this lean. Add a port only when a test must run on more than one provider or offline; provider-specific features stay plugin fixtures. Emulators are conveniences, not truth: since March 2026 the LocalStack image needs an auth token (its free tier is non-commercial), so the AWS plugin defaults to moto and uses LocalStack only when a token is configured.
