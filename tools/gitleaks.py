#!/usr/bin/env python3
"""Install the pinned Gitleaks, and scan what a commit will contain or what every commit contained (ADR 0027).

    python tools/gitleaks.py install    download the release, check its SHA-256 and unpack it (`just setup`)
    python tools/gitleaks.py staged     scan the staged files (the pre-commit hook)
    python tools/gitleaks.py history    scan every commit (`just scan-history`, in CI)

The staged scan reads the files from the index instead of git's diff, which git attributes can empty; the history scan
has git ignore them. Both check the binary and the rules before each use. They do trust the Python and the git that run
them. The hook and the recipe use `python -I`, so that no file in this folder or on PYTHONPATH stands in for a module.
"""

import sys  # built in, so no file can stand in for it; every other import, `__future__` too, comes after the next lines

if __name__ == "__main__" and not sys.flags.safe_path:
    sys.path.pop(0)  # this folder, when started without -I, as `just setup` does

import hashlib
import os
import platform
import re
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

VERSION = "8.30.1"
# From gitleaks_8.30.1_checksums.txt in the release. An update changes VERSION and all six.
ARCHIVES = {
    ("Darwin", "arm64"): ("darwin_arm64.tar.gz", "b40ab0ae55c505963e365f271a8d3846efbc170aa17f2607f13df610a9aeb6a5"),
    ("Darwin", "x64"): ("darwin_x64.tar.gz", "dfe101a4db2255fc85120ac7f3d25e4342c3c20cf749f2c20a18081af1952709"),
    ("Linux", "arm64"): ("linux_arm64.tar.gz", "e4a487ee7ccd7d3a7f7ec08657610aa3606637dab924210b3aee62570fb4b080"),
    ("Linux", "x64"): ("linux_x64.tar.gz", "551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb"),
    ("Windows", "arm64"): ("windows_arm64.zip", "b95f5e4f5c425cedca7ee203d9afd29597e692c4924a12ed42f970537c72cc0f"),
    ("Windows", "x64"): ("windows_x64.zip", "d29144deff3a68aa93ced33dddf84b7fdc26070add4aa0f4513094c8332afc4e"),
}
MACHINES = {"x86_64": "x64", "amd64": "x64", "arm64": "arm64", "aarch64": "arm64"}
# Only the rules built into the binary, whatever .gitleaks.toml the repository holds.
RULES = b"[extend]\nuseDefault = true\n"
SUBMODULE = "160000"
# Every ref, each side of a merge, and every file as text, whatever an attributes file or a text converter says.
LOG_OPTIONS = "--all --full-history --text --no-textconv --diff-merges=separate"


def release() -> tuple[str, str]:
    """The name and the SHA-256 of the release archive for this machine."""
    system, machine = platform.system(), platform.machine()
    found = ARCHIVES.get((system, MACHINES.get(machine.lower(), machine)))
    if not found:
        sys.exit(f"Gitleaks {VERSION} has no pinned release for {system} on {machine}.")
    suffix, sha256 = found
    return f"gitleaks_{VERSION}_{suffix}", sha256


def install_dir() -> Path:
    """Where Gitleaks lives: outside the repository, in a folder the agents' sandbox can read but not write."""
    return Path.home() / ".local/share/gitleaks" / VERSION


def digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def binary_name(archive: Path) -> str:
    return "gitleaks.exe" if archive.suffix == ".zip" else "gitleaks"


def packed_binary(archive: Path) -> bytes:
    """The program inside a release archive."""
    name = binary_name(archive)
    if archive.suffix == ".zip":
        with zipfile.ZipFile(archive) as packed:
            return packed.read(name)
    with tarfile.open(archive, "r:gz") as packed:
        member = packed.extractfile(name)
        if member is None:
            sys.exit(f"{archive} holds no program named {name}.")
        return member.read()


def unpack(archive: Path, sha256: str, target: Path) -> None:
    """Install a release archive into `target`, replacing what is there, if its SHA-256 is the expected one.

    The archive stays next to the binary: each scan compares the binary with it (see `verified`).
    """
    if (got := digest(archive.read_bytes())) != sha256:
        sys.exit(f"{archive.name} has SHA-256 {got}, not {sha256}. Nothing was installed.")
    content = packed_binary(archive)
    if target.exists():
        shutil.rmtree(target)
    (target / "rules").mkdir(parents=True)
    shutil.copyfile(archive, target / archive.name)
    (target / "rules" / "gitleaks.toml").write_bytes(RULES)
    binary = target / binary_name(archive)
    binary.write_bytes(content)
    binary.chmod(0o755)


def problem(target: Path, name: str, sha256: str) -> str | None:
    """Why the install in `target` can't be used, or None. HOME decides where it is, so its place proves nothing."""
    archive, rules = target / name, target / "rules" / "gitleaks.toml"
    binary = target / binary_name(archive)
    for path in (archive, binary, rules):
        if not path.is_file():
            return f"{path} is missing."
    if digest(archive.read_bytes()) != sha256:
        return f"{archive} is not the Gitleaks {VERSION} release."
    if digest(binary.read_bytes()) != digest(packed_binary(archive)):
        return f"{binary} is not the program from the Gitleaks {VERSION} release."
    if rules.read_bytes() != RULES:
        return f"{rules} doesn't hold the pinned rules."
    # Gitleaks would read a .gitleaksignore from this folder.
    if extra := sorted(path for path in rules.parent.iterdir() if path != rules):
        return f"{extra[0]} doesn't belong there."
    return None


def install() -> None:
    name, sha256 = release()
    target = install_dir()
    if problem(target, name, sha256) is None:
        print(f"Gitleaks {VERSION} is already in {target}")
        return
    url = f"https://github.com/gitleaks/gitleaks/releases/download/v{VERSION}/{name}"
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / name
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                archive.write_bytes(response.read())
        except OSError as error:
            sys.exit(f"Could not download {url}: {error}")
        unpack(archive, sha256, target)
    print(f"Installed Gitleaks {VERSION} in {target}")


def git_env() -> dict[str, str]:
    """git then reads each object as it is stored, not as `git replace` shows it."""
    return {**os.environ, "GIT_NO_REPLACE_OBJECTS": "1"}


def git(*args: str, stdin: bytes = b"") -> bytes:
    """Run git on this repository."""
    return subprocess.run(  # noqa: S603 - a fixed command; only paths and object names from git itself vary
        ["git", *args],  # noqa: S607 - git is found on PATH by design
        env=git_env(),
        input=stdin,
        stdout=subprocess.PIPE,
        check=True,
    ).stdout


def base_tree() -> str:
    """The tree this commit builds on: HEAD's, or the empty tree for a first commit."""
    try:
        return git("rev-parse", "--verify", "--quiet", "HEAD^{tree}").decode().strip()
    except subprocess.CalledProcessError:
        return git("hash-object", "-t", "tree", "--stdin").decode().strip()


def copy_staged(target: Path) -> int:
    """Copy each added or changed file out of the index, under its path in the repository; return how many."""
    options = ("--cached", "--raw", "-z", "--no-renames", "--diff-filter=d", "--no-abbrev")
    fields = git("diff-index", *options, base_tree()).split(b"\0")[:-1]
    copied = 0
    for entry, path in zip(fields[::2], fields[1::2], strict=True):
        _, mode, _, blob, _ = entry.decode().split(" ")
        if mode == SUBMODULE:
            continue
        file = target / os.fsdecode(path)
        file.parent.mkdir(parents=True, exist_ok=True)
        # "x" fails when two paths become one, as on a file system that ignores case, instead of losing a file.
        with file.open("xb") as out:
            out.write(git("cat-file", "blob", blob))
        copied += 1
    return copied


def checked_install() -> Path:
    """The folder of the install, once it is proven to be the pinned one."""
    name, sha256 = release()
    target = install_dir()
    if why := problem(target, name, sha256):
        sys.exit(f"{why} Run `just setup` to install Gitleaks {VERSION}.")
    return target


def scan(target: Path, *command: str, cwd: str, stderr: int | None = None) -> subprocess.CompletedProcess[bytes]:
    """Run the checked install in `target` with the pinned rules. It exits with 1 if it found something."""
    rules = target / "rules"
    # Gitleaks parses what git prints, which a person's git settings can change: with color.ui=always it finds nothing.
    own_settings_off = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    return subprocess.run(  # noqa: S603 - the binary was just checked
        [
            str(target / binary_name(Path(release()[0]))),
            *command,
            f"--config={rules / 'gitleaks.toml'}",
            f"--gitleaks-ignore-path={rules}",
            "--ignore-gitleaks-allow",
            "--redact",
            "--verbose",
            "--no-banner",
        ],
        cwd=cwd,
        env=git_env() | own_settings_off,
        stderr=stderr,
        check=False,
    )


def staged() -> int:
    """Scan the staged files and return Gitleaks' exit code: 0 only if it found nothing."""
    target = checked_install()
    with tempfile.TemporaryDirectory() as tmp:
        # One level down: Gitleaks always reads a .gitleaksignore at the top of the folder it scans.
        try:
            copied = copy_staged(Path(tmp) / "staged")
        except (OSError, subprocess.CalledProcessError) as error:
            sys.exit(f"Could not copy the staged files to scan them: {error}")
        if not copied:
            print("No staged files to scan.")
            return 0
        # From inside, on ".": Gitleaks skips paths such as node_modules/, and TMPDIR could put the copy under one.
        return scan(target, "dir", ".", cwd=tmp).returncode


def history() -> int:
    """Scan every commit of every ref and return 0 only if git showed them all and Gitleaks found nothing."""
    target = checked_install()
    with tempfile.TemporaryDirectory() as tmp:
        # A mirror has no files checked out, so Gitleaks finds no .gitleaksignore or .gitleaks.toml in it.
        try:
            if git("rev-parse", "--is-shallow-repository").strip() == b"true":
                sys.exit("This is a shallow clone, without the whole history. Run `git fetch --unshallow` first.")
            repository = os.fsdecode(git("rev-parse", "--path-format=absolute", "--git-common-dir")).rstrip("\r\n")
            git("clone", "--quiet", "--mirror", repository, str(Path(tmp) / "history.git"))
        except (OSError, subprocess.CalledProcessError) as error:
            sys.exit(f"Could not copy the history to scan it: {error}")
        command = ("git", "history.git", f"--log-opts={LOG_OPTIONS}", "--no-color")
        result = scan(target, *command, cwd=tmp, stderr=subprocess.PIPE)
    log = result.stderr.decode(errors="replace")
    print(log, end="", file=sys.stderr)
    # When its `git log` fails, Gitleaks logs the error, scans what it got, if anything, and still exits with 0.
    if re.search(r"^\S+ ERR ", log, re.MULTILINE):
        sys.exit("Gitleaks could not read the whole history, so this scan proves nothing. See the error above.")
    return result.returncode


def main() -> int:
    if sys.argv[1:] == ["install"]:
        install()
        return 0
    if sys.argv[1:] == ["staged"]:
        return staged()
    if sys.argv[1:] == ["history"]:
        return history()
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
