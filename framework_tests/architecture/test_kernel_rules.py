"""P0-03: qakit imports no cloud, AI or load-testing SDK and never names a plugin (sections 2, 4 and 6).

The rule lives in kernel_rules.py next to this file. It is loaded by file path inside a fixture, never
by module name, so it also loads under pytest's importlib import mode. Seeded violations are written
to throw-away trees in tmp_path; nothing here writes a source file into the repo tree.
"""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
HELPER = Path(__file__).with_name("kernel_rules.py")

KERNEL = "packages/qakit/src/qakit"
SEEDED = f"{KERNEL}/seeded.py"

FAKE_PLUGIN_PYPROJECT = """\
[project]
name = "qakit-azure"
version = "0.0.0"

[project.entry-points."qakit.plugins"]
azure = "qakit_azure.plugin:AzurePlugin"
"""

KernelViolations = Callable[[Path], list[str]]


@pytest.fixture
def kernel_violations() -> KernelViolations:
    """The rule under test, loaded from kernel_rules.py by its file path."""
    spec = importlib.util.spec_from_file_location("kernel_rules", HELPER)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.kernel_violations


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def _fake_repo(root: Path, seeded_source: str) -> Path:
    """A small kernel with one seeded module, beside a fake plugin in plugins/cloud-azure."""
    _write(root / KERNEL / "__init__.py", '"""A stand-in kernel."""\n')
    _write(root / SEEDED, seeded_source)
    plugin = root / "plugins" / "cloud-azure"
    _write(plugin / "pyproject.toml", FAKE_PLUGIN_PYPROJECT)
    _write(plugin / "src" / "qakit_azure" / "__init__.py", "")
    _write(plugin / "src" / "acme_bridge" / "__init__.py", "")
    return root


def test_qakit_in_the_repo_has_no_sdk_import_and_names_no_plugin(kernel_violations: KernelViolations) -> None:
    """The real qakit package breaks none of the kernel rules; each violation is listed if it does."""
    violations = kernel_violations(REPO_ROOT)

    assert violations == [], "\n".join(violations)


def test_a_seeded_boto3_import_fails_the_framework_tests_and_names_the_file(tmp_path: Path) -> None:
    """In a copy of the repo with `import boto3` added to qakit, the real-tree test fails and names the file."""
    shutil.copytree(REPO_ROOT / "packages", tmp_path / "packages", ignore=shutil.ignore_patterns("__pycache__"))
    copied_tests = tmp_path / "framework_tests" / "architecture"
    copied_tests.mkdir(parents=True)
    shutil.copy2(HELPER, copied_tests / HELPER.name)
    shutil.copy2(__file__, copied_tests / Path(__file__).name)
    seeded = f"{KERNEL}/seeded_sdk.py"
    _write(tmp_path / seeded, "import boto3\n")
    real_tree_test = test_qakit_in_the_repo_has_no_sdk_import_and_names_no_plugin.__name__

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            f"framework_tests/architecture/{Path(__file__).name}::{real_tree_test}",
            "-q",
            "-p",
            "no:cacheprovider",
            "-p",
            "no:qakit",
        ],
        cwd=tmp_path,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=300,
    )

    output = f"exit={result.returncode}\nstdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    assert result.returncode == 1, output
    assert f"{seeded}:1:" in result.stdout, output


@pytest.mark.parametrize(
    ("source", "line"),
    [
        pytest.param("import boto3\n", 1, id="cloud-sdk"),
        pytest.param('"""Seeded."""\n\nfrom anthropic import Anthropic\n', 3, id="ai-sdk"),
        pytest.param('"""Seeded."""\n\nimport locust\n', 3, id="load-testing-sdk"),
        pytest.param("from google import genai\n", 1, id="from-package-import-sdk"),
        pytest.param('import importlib\n\nimportlib.import_module("boto3")\n', 3, id="import-module-literal"),
        pytest.param('__import__("openai")\n', 1, id="dunder-import-literal"),
        pytest.param(
            "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n    import boto3\n", 4, id="type-checking-import"
        ),
        pytest.param("import qakit_reporting\n", 1, id="qakit-prefixed-import"),
        pytest.param("import acme_bridge\n", 1, id="package-found-in-plugins"),
        pytest.param('FOLDER = "plugins/cloud-azure"\n', 1, id="plugin-folder-in-string"),
        pytest.param('"""Works with qakit-azure."""\n', 1, id="plugin-distribution-in-docstring"),
        pytest.param(
            'def pick(provider: str) -> bool:\n    return provider == "azure"\n', 2, id="registered-plugin-name"
        ),
    ],
)
def test_a_seeded_violation_is_reported_with_its_file_and_line(
    kernel_violations: KernelViolations, tmp_path: Path, source: str, line: int
) -> None:
    """Each banned import or plugin name in qakit is reported as `<file>:<line>: <reason>`."""
    violations = kernel_violations(_fake_repo(tmp_path, source))

    assert violations, f"nothing reported for:\n{source}"
    prefix = f"{SEEDED}:{line}: "
    assert all(v.startswith(prefix) and len(v) > len(prefix) for v in violations), violations


@pytest.mark.parametrize(
    "source",
    [
        pytest.param('HOOK = "qakit_report_ready"\n', id="core-hookspec-name"),
        pytest.param(
            '"""Settings can select azure or another provider."""\n\n\ndef azure() -> None:\n    """azure"""\n',
            id="registered-name-in-docstrings",
        ),
        pytest.param("import azure_like\n", id="module-sharing-only-a-prefix"),
        pytest.param("from . import locust\nfrom .azure import client\n", id="relative-imports"),
    ],
)
def test_an_allowed_line_in_qakit_is_not_reported(
    kernel_violations: KernelViolations, tmp_path: Path, source: str
) -> None:
    """Names that only look like a banned SDK or a plugin pass, even with a plugin installed beside qakit."""
    assert kernel_violations(_fake_repo(tmp_path, source)) == []


def test_a_tree_without_qakit_source_is_an_error_not_a_pass(
    kernel_violations: KernelViolations, tmp_path: Path
) -> None:
    """If the qakit sources have moved, the rule raises FileNotFoundError instead of reporting nothing."""
    _write(tmp_path / "packages" / "core" / "src" / "qakit" / "__init__.py", "")

    with pytest.raises(FileNotFoundError):
        kernel_violations(tmp_path)
