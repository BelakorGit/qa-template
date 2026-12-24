"""What qakit may never import or name (blueprint sections 2, 4 and 6), read from its source with ast.

The code under test is parsed and never imported, so the rules need no SDK and no plugin installed.
"""

from __future__ import annotations

import ast
import re
import tomllib
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple

# Import names, not distribution names. A name also covers everything below it: azure covers azure.identity.
BANNED_SDKS = {
    "cloud": (
        "boto3",
        "botocore",
        "aioboto3",
        "aiobotocore",
        "azure",
        "msal",
        "google.cloud",
        "google.auth",
        "googleapiclient",
    ),
    "AI": (
        "anthropic",
        "claude_agent_sdk",
        "openai",
        "google.genai",
        "google.generativeai",
        "pydantic_ai",
        "pydantic_evals",
        "genai_prices",
        "litellm",
        "langchain",
        "deepeval",
        "mcp",
    ),
    "load-testing": ("locust",),
}

# Section 6 names plugin packages qakit_<name>. Core's hookspecs share the prefix, so only imports are matched on it.
PLUGIN_PACKAGE_PREFIX = "qakit_"


class PluginNames(NamedTuple):
    """The names of the plugins on disk, so deleting a plugin needs no edit here."""

    packages: frozenset[str]
    distinctive: frozenset[str]  # folder, distribution and package names: matched as words in any string
    registered: frozenset[str]  # entry-point names, ordinary words such as "azure": matched exactly


def kernel_violations(root: Path) -> list[str]:
    """Every break of the kernel rules under `root`, each as `<file>:<line>: <reason>`."""
    kernel = root / "packages" / "qakit"
    sources = sorted(kernel.rglob("*.py"))
    if not sources:
        raise FileNotFoundError(f"no qakit source under {kernel}")
    plugins = _plugin_names(root)
    return [
        f"{path.relative_to(root).as_posix()}:{line}: {reason}"
        for path in sources
        for line, reason in _file_violations(ast.parse(path.read_bytes(), filename=str(path)), plugins)
    ]


def _plugin_names(root: Path) -> PluginNames:
    packages: set[str] = set()
    distinctive: set[str] = set()
    registered: set[str] = set()
    for pyproject in root.glob("plugins/*/pyproject.toml"):
        project = tomllib.loads(pyproject.read_text(encoding="utf-8")).get("project", {})
        packages |= {p.stem for p in pyproject.parent.glob("src/*") if p.stem.isidentifier() and p.stem[0] != "_"}
        distinctive |= {pyproject.parent.name, project.get("name", pyproject.parent.name)}
        registered |= set(project.get("entry-points", {}).get("qakit.plugins", {}))
    return PluginNames(frozenset(packages), frozenset(distinctive | packages), frozenset(registered))


def _file_violations(tree: ast.Module, plugins: PluginNames) -> Iterator[tuple[int, str]]:
    docstrings = _docstring_ids(tree)
    for node in ast.walk(tree):
        if not isinstance(node, ast.stmt | ast.expr):
            continue  # only statements and expressions carry a line number
        if reason := _import_reason(_imported_names(node), plugins):
            yield node.lineno, reason
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield from (
                (node.lineno, f"names the plugin {name!r}; core finds plugins through entry points")
                for name in _plugins_named(node.value, plugins, is_docstring=id(node) in docstrings)
            )


def _imported_names(node: ast.AST) -> list[str]:
    """The absolute dotted names a node imports. `from a import b` gives a.b, since b may be a module."""
    match node:
        case ast.Import(names=names):
            return [alias.name for alias in names]
        case ast.ImportFrom(module=str(module), names=names, level=0):
            return [f"{module}.{alias.name}" for alias in names]
        case ast.Call(
            func=ast.Name(id="__import__" | "import_module") | ast.Attribute(attr="import_module"),
            args=[ast.Constant(value=str(name)), *_],
        ):
            return [name]
        case _:
            return []


def _import_reason(names: list[str], plugins: PluginNames) -> str | None:
    for name in names:
        for kind, sdks in BANNED_SDKS.items():
            if any(f"{name}.".startswith(f"{sdk}.") for sdk in sdks):
                return f"imports {name}, a {kind} SDK; it belongs in a plugin behind a port"
        package = name.partition(".")[0]
        if package.startswith(PLUGIN_PACKAGE_PREFIX) or package in plugins.packages:
            return f"imports the plugin package {package}; core never depends on a plugin"
    return None


def _plugins_named(text: str, plugins: PluginNames, *, is_docstring: bool) -> list[str]:
    found = {name for name in plugins.distinctive if re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", text)}
    if not is_docstring and text in plugins.registered:
        found.add(text)
    return sorted(found)


def _docstring_ids(tree: ast.Module) -> set[int]:
    found: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            match node.body:
                case [ast.Expr(value=ast.Constant(value=str()) as docstring), *_]:
                    found.add(id(docstring))
                case _:
                    pass
    return found
