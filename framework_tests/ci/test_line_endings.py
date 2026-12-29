"""P0-12: `.gitattributes` fixes line endings (section 0, Windows and company networks).

The test asks git, and needs no network.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def _git(*args: str, stdin: str = "") -> str:
    """Run git with no settings or attributes of this machine or user, only the repository's own."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_ATTR_NOSYSTEM="1")
    result = subprocess.run(
        ["git", "-c", f"core.attributesFile={os.devnull}", *args],
        cwd=REPO_ROOT,
        env=env,
        input=stdin,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


def test_git_checks_out_every_tracked_file_with_lf_and_hides_none_from_a_diff() -> None:
    """Text files get LF line endings on every system, and no attribute takes a file's text out of git's diff."""
    assert (REPO_ROOT / ".gitattributes").is_file(), ".gitattributes does not exist"
    tracked = _git("ls-files", "-z")
    assert tracked, "git tracks no file here"

    fields = _git("check-attr", "--stdin", "-z", "text", "eol", "diff", "binary", stdin=tracked).split("\0")[:-1]

    expected = {"text": "auto", "eol": "lf", "diff": "unspecified", "binary": "unspecified"}
    checked = list(zip(fields[::3], fields[1::3], fields[2::3], strict=True))
    assert len(checked) == len(expected) * tracked.count("\0")
    assert [(path, name, value) for path, name, value in checked if value != expected[name]] == []
    # A file committed with CRLF would be changed by the first commit after this attribute.
    assert [line for line in _git("ls-files", "--eol").splitlines() if line.startswith(("i/crlf", "i/mixed"))] == []
