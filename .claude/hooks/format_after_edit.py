#!/usr/bin/env python3
"""PostToolUse(Edit|Write|MultiEdit): ruff format and ruff check --fix on the edited Python file,
then feed back what ruff couldn't fix. Does nothing until ruff is installed (phase 0)."""

from __future__ import annotations

import shutil
import subprocess

from _lib import ROOT, block, project_environment, read_event, rel


def ruff() -> str | None:
    local = project_environment() / "bin" / "ruff"
    return str(local) if local.exists() else shutil.which("ruff")


def main() -> None:
    path = (read_event().get("tool_input") or {}).get("file_path", "")
    exe = ruff()
    if not path.endswith(".py") or not exe:
        return
    subprocess.run([exe, "format", "--quiet", path], cwd=ROOT, capture_output=True, check=False)
    res = subprocess.run(
        [exe, "check", "--fix", "--quiet", "--output-format", "concise", path],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
    )
    if res.returncode and res.stdout.strip():
        block(f"ruff fixed what it could in {rel(path)}; these remain:\n{res.stdout.strip()[:3000]}")


if __name__ == "__main__":
    main()
