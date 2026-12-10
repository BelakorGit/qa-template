"""Sandbox stand-ins: the empty files or /dev/null mounts the sandbox puts over protected names."""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from _lib import is_standin


def test_a_dev_null_mount_is_a_standin() -> None:
    assert is_standin(Path(os.devnull))


def test_an_empty_file_is_a_standin(tmp_path: Path) -> None:
    empty = tmp_path / ".bashrc"
    empty.write_text("")
    assert is_standin(empty)


def test_a_file_with_content_is_not(tmp_path: Path) -> None:
    real = tmp_path / ".mcp.json"
    real.write_text('{"mcpServers": {}}\n')
    assert not is_standin(real)


def test_a_directory_or_a_missing_path_is_not(tmp_path: Path) -> None:
    assert not is_standin(tmp_path)
    assert not is_standin(tmp_path / "missing")
