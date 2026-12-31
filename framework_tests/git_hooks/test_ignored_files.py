"""P0-14: what the repository's .gitignore keeps out of Git (section 7).

The test asks git itself, in a throwaway repository that holds a copy of the file, so it needs no network.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_git_ignores_the_root_secrets_folder_and_no_other(tmp_path: Path) -> None:
    """A file in the project's secrets folder stays out of Git, while a package folder of that name is tracked."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    shutil.copy2(REPO_ROOT / ".gitignore", tmp_path / ".gitignore")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, env=env, capture_output=True, check=True, timeout=60)
    codes = {}

    for path in ("secrets/token.txt", "packages/x/secrets/token.txt"):
        # git reads a person's own excludes file even without a global config, so it gets an empty one here.
        command = ["git", "-c", f"core.excludesFile={os.devnull}", "check-ignore", "--quiet", path]
        codes[path] = subprocess.run(
            command, cwd=tmp_path, env=env, capture_output=True, check=False, timeout=60
        ).returncode

    # check-ignore exits with 0 for an ignored path and 1 for one that git would take.
    assert codes == {"secrets/token.txt": 0, "packages/x/secrets/token.txt": 1}
