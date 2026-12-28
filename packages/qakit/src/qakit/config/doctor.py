"""The checks `qakit doctor` runs on a setup (blueprint sections 5 and 14)."""

import platform
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

from .settings import ConfigError, load_settings

_UV_TIMEOUT_SECONDS = 10


class Check(NamedTuple):
    """The result of one check. The detail of a failed one says what to fix."""

    name: str
    passed: bool
    detail: str


def check_settings(project: Path) -> Check:
    """The settings of the project load."""
    try:
        settings = load_settings(project)
    except ConfigError as error:
        return Check("settings", False, str(error))
    return Check("settings", True, f"env {settings.env}, apps: {', '.join(settings.apps) or 'none'}")


def check_python(project: Path) -> Check:
    """Reports the version only: qakit doesn't install on a Python older than its requires-python."""
    return Check("python", True, platform.python_version())


def check_uv(project: Path) -> Check:
    """uv is on PATH and runs. Its version is only reported: uv itself refuses one below required-version."""
    uv = shutil.which("uv")
    if uv is None:
        return Check("uv", False, "not found on PATH; install it, or start this command with `uv run`")
    try:
        result = subprocess.run(  # noqa: S603 - a fixed argument list, and uv from PATH by design
            [uv, "--version"], capture_output=True, check=True, encoding="utf-8", timeout=_UV_TIMEOUT_SECONDS
        )
    except (OSError, subprocess.SubprocessError) as error:
        return Check("uv", False, f"{uv} doesn't run ({type(error).__name__}); reinstall uv")
    return Check("uv", True, result.stdout.strip())


# Later checks (browsers, the app under test, plugin health) join this list.
CHECKS: tuple[Callable[[Path], Check], ...] = (check_settings, check_python, check_uv)
