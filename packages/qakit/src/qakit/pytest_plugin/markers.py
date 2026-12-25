"""Markers: a test's type, from its folder, and where it may run (blueprint section 14)."""

from collections.abc import Generator
from pathlib import Path

import pytest

from .run import SETTINGS

_TYPES = {
    "ui": "browser tests",
    "api": "API tests",
    "contract": "contract tests",
    "integration": "integration tests",
    "perf": "performance tests",
    "security": "security tests",
    "a11y": "accessibility tests",
    "visual": "visual regression tests",
    "resilience": "resilience tests",
    "mobile": "mobile tests",
    "ai_eval": "evaluations of AI features",
    "synthetic": "production monitoring checks",
}
_POLICY = {
    "prod_safe": "prod_safe: read-only, safe against production",
    "destructive": "destructive: changes shared state; needs allow_destructive",
    "requires": "requires(port): needs a capability provided by a plugin",
    "quarantine": "quarantine(ticket): known flaky, excluded from gating lanes",
}
# The type of each folder under tests/ (section 5). Two levels are looked up before one.
_FOLDERS: dict[tuple[str, ...], str] = {
    **{(name,): name for name in _TYPES},
    ("performance",): "perf",
    ("ai_evals",): "ai_eval",
    ("ui", "a11y"): "a11y",
    ("ui", "visual"): "visual",
}


def pytest_configure(config: pytest.Config) -> None:
    """Register the type markers, and the policy markers the project doesn't declare itself."""
    for name, meaning in _TYPES.items():
        config.addinivalue_line("markers", f"{name}: {meaning}, set from the folder")
    declared = {line.split(":")[0].split("(")[0].strip() for line in config.getini("markers")}
    for name, line in _POLICY.items():
        if name not in declared:
            config.addinivalue_line("markers", line)


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> Generator[None]:
    """Mark each test with its type before `-m` is applied, then drop the tests this environment refuses.

    The policy comes after the ordinary hooks, so a marker that a conftest adds counts too.
    """
    for item in items:
        if test_type := _type_of(item.path, config.rootpath):
            item.add_marker(test_type)
    yield
    settings = config.stash[SETTINGS]

    def allowed(item: pytest.Item) -> bool:
        if settings.env == "prod" and not item.get_closest_marker("prod_safe"):
            return False
        return settings.allow_destructive or not item.get_closest_marker("destructive")

    if refused := [item for item in items if not allowed(item)]:
        config.hook.pytest_deselected(items=refused)
        items[:] = [item for item in items if allowed(item)]


def _type_of(path: Path, root: Path) -> str | None:
    if not path.is_relative_to(root / "tests"):
        return None
    folders = path.relative_to(root / "tests").parts[:-1]
    return _FOLDERS.get(folders[:2]) or _FOLDERS.get(folders[:1])
