"""P0-09: the runner image, the devcontainer that uses it, and the CI job that builds it (sections 3, 16 and 22).

The tests read files and need no Docker and no network. `docker/check.sh` is the proof that the image builds and works;
a person and CI run it. Here it only runs against a stand-in `docker`. The tests of the CI workflow are skipped in a
project that deleted `.github/`, which is optional (section 5).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from fnmatch import fnmatch
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
DOCKERFILE = "docker/Dockerfile"
DEVCONTAINER = ".devcontainer/devcontainer.json"
WORKFLOW = ".github/workflows/runner-image.yml"
CHECK_SCRIPT = "docker/check.sh"

PLAYWRIGHT = "mcr.microsoft.com/playwright/python:"
UV_IMAGE = "ghcr.io/astral-sh/uv:"
NODE_IMAGE = "node:"
MARKER = "QA_TEMPLATE_DEVCONTAINER"
ENVIRONMENT = "/home/pwuser/qa-template/.venv"

INSTALL_LINE = "uv run prek install --config .pre-commit-config.yaml"
GITLEAKS_LINE = "uv run --no-sync python tools/gitleaks.py install"


def _text(relative: str) -> str:
    path = REPO_ROOT / relative
    assert path.is_file(), f"{relative} does not exist"
    return path.read_text(encoding="utf-8")


def _code(text: str) -> str:
    """The text without its comment lines."""
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))


def _workflow() -> str:
    """The runner-image workflow without its comments.

    A project on another CI vendor deletes `.github/`, and then there is nothing to check. With `.github/` there, a
    missing workflow fails.
    """
    if not (REPO_ROOT / ".github").is_dir():
        pytest.skip("No .github/ folder: this project runs another CI, so it has no runner-image workflow (P0-09).")
    return _code(_text(WORKFLOW))


def _instructions() -> list[tuple[str, str]]:
    """The Dockerfile's instructions in order, as (name, arguments), with continued lines and heredocs joined."""
    lines = iter(_text(DOCKERFILE).splitlines())
    found: list[str] = []
    buffer = ""
    for line in lines:
        if line.lstrip().startswith("#") or not line.strip():
            continue
        buffer += line.rstrip().removesuffix("\\") + " "
        if line.rstrip().endswith("\\"):
            continue
        for delimiter in re.findall(r"<<-?\s*[\"']?([A-Za-z_]\w*)", buffer):
            for body in lines:
                if body.strip() == delimiter:
                    break
                buffer += "\n" + body
        found.append(buffer.strip())
        buffer = ""
    return [(name.upper(), rest.strip()) for name, _, rest in (text.partition(" ") for text in found)]


def _stages() -> dict[str, str]:
    """Each named build stage and the image or stage it starts from."""
    stages = {}
    for name, args in _instructions():
        parts = [p for p in args.split() if not p.startswith("--")]
        if name == "FROM" and len(parts) == 3 and parts[1].lower() == "as":
            stages[parts[2]] = parts[0]
    return stages


def _pulled_images() -> list[str]:
    """Every image a build of the Dockerfile pulls: base images, COPY --from, mounts and the syntax directive."""
    stages = _stages()
    images = re.findall(r"(?mi)^#\s*syntax\s*=\s*(\S+)", _text(DOCKERFILE))
    for name, args in _instructions():
        refs = []
        if name == "FROM":
            refs = [p for p in args.split() if not p.startswith("--")][:1]
        elif name in ("COPY", "ADD"):
            refs = re.findall(r"--from=(\S+)", args)
        elif name == "RUN":
            refs = [ref for mount in re.findall(r"--mount=(\S+)", args) for ref in re.findall(r"\bfrom=([^,]+)", mount)]
        images += [r for r in refs if r not in stages and r != "scratch" and not r.isdigit()]
    return images


def _base_image() -> str:
    """The image the finished runner image starts from."""
    froms = [args for name, args in _instructions() if name == "FROM"]
    assert froms, f"{DOCKERFILE} has no FROM"
    image = next(p for p in froms[-1].split() if not p.startswith("--"))
    stages = _stages()
    while image in stages:
        image = stages[image]
    return image


def _image(prefix: str) -> str:
    found = {i.removeprefix("docker.io/library/") for i in _pulled_images()}
    matching = [i for i in found if i.startswith(prefix)]
    assert len(matching) == 1, f"expected one image starting with {prefix!r}, got {sorted(found)}"
    return matching[0]


def _last_user() -> tuple[int, str]:
    """Where the last USER instruction stands, and the user it names."""
    users = [(k, args) for k, (name, args) in enumerate(_instructions()) if name == "USER"]
    assert users, f"{DOCKERFILE} has no USER, so it runs as root"
    return users[-1]


def _devcontainer() -> dict[str, Any]:
    return json.loads(_text(DEVCONTAINER))


def test_the_image_has_the_same_playwright_version_as_the_python_package() -> None:
    """The browsers in the image fit the Playwright that uv.lock installs, on the Ubuntu 26.04 variant."""
    locked = [p["version"] for p in tomllib.loads(_text("uv.lock"))["package"] if p["name"] == "playwright"]
    assert len(locked) == 1, f"uv.lock holds these Playwright versions: {locked}"

    base = _base_image()

    tag = re.fullmatch(re.escape(PLAYWRIGHT) + r"v(\d+\.\d+\.\d+)-resolute@sha256:[0-9a-f]{64}", base)
    assert tag, f"the runner image starts from {base}"
    assert tag.group(1) == locked[0]


def test_every_image_the_dockerfile_pulls_is_pinned_by_digest() -> None:
    """Section 16: a tag can move, so each image is named by an exact version tag and a digest."""
    images = _pulled_images()

    unpinned = [i for i in images if not re.search(r":[\w.-]+@sha256:[0-9a-f]{64}$", i)]

    assert unpinned == []
    uv = re.fullmatch(re.escape(UV_IMAGE) + r"(\d+)\.(\d+)\.(\d+)@sha256:[0-9a-f]{64}", _image(UV_IMAGE))
    assert uv, "the uv image has no exact version tag"
    build = tomllib.loads(_text("packages/qakit/pyproject.toml"))["build-system"]["requires"]
    minor = [v for r in build if r.startswith("uv_build") for v in re.findall(r">=(\d+\.\d+)", r)]
    assert [f"{uv.group(1)}.{uv.group(2)}"] == minor, f"uv {uv.group(0)} doesn't fit {build}"
    node = re.fullmatch(NODE_IMAGE + r"(\d+)\.\d+\.\d+-trixie-slim@sha256:[0-9a-f]{64}", _image(NODE_IMAGE))
    assert node, "the Node image has no exact version tag"
    assert int(node.group(1)) >= 24, "Node 22's own npm ignores min-release-age"


def test_the_image_installs_a_pinned_just_that_every_user_can_run() -> None:
    """just comes from one exact release, outside root's home, and uv downloads no Python of its own."""
    code = " \n".join(f"{name} {args}" for name, args in _instructions())

    assert re.search(r"\buv\s+tool\s+install\b[^&;|\n]*\brust-just==1\.59\.0\b", code), "just isn't pinned"
    assert re.search(r"\bUV_TOOL_DIR[= ][\"']?/opt/uv-tools\b", code)
    assert re.search(r"\bUV_TOOL_BIN_DIR[= ][\"']?/usr/local/bin\b", code)
    env = " ".join(args for name, args in _instructions() if name == "ENV")
    assert re.search(r"\bUV_PYTHON_DOWNLOADS[= ][\"']?never\b", env)


def test_the_image_sets_npms_release_cooldown() -> None:
    """Section 22: npm in the image takes no release younger than seven days, also outside the repository."""
    runs = [args for name, args in _instructions() if name == "RUN"]
    commands = [c.strip() for run in runs for c in re.split(r"&&|\|\||;|\n", run)]

    setting = [c for c in commands if re.search(r"\bmin-release-age[= ]+[\"']?7\b", c)]

    assert setting, f"{DOCKERFILE} never sets min-release-age=7"
    assert any(
        re.search(r"\bnpm\s+(config\s+)?set\b.*(\s--global\b|\s-g\b|\s--location[= ]global\b)", c)
        or re.search(r">>?\s*\S*npmrc\b|\btee\b[^|]*npmrc\b", c)
        for c in setting
    ), f"the setting isn't in npm's global config: {setting}"


def test_npm_ci_refuses_an_npm_that_ignores_the_cooldown() -> None:
    """npm older than 11.10 shows min-release-age but ignores it, so the repository asks for 11.10 or later."""
    package = json.loads(_text("package.json"))
    lock = json.loads(_text("package-lock.json"))

    assert package["engines"].get("npm") in (">=11.10", ">=11.10.0"), package["engines"]
    assert lock["packages"][""]["engines"] == package["engines"], "package-lock.json is out of date"
    settings = _code(_text(".npmrc")).split()
    assert "engine-strict=true" in settings  # without it npm only warns about an engine that doesn't match
    assert "min-release-age=7" in settings


def test_the_image_runs_as_pwuser_who_gets_gitleaks() -> None:
    """Gitleaks goes into the home of the user that runs the tests, and UID 1000 is free for that user."""
    position, user = _last_user()

    assert user == "pwuser"
    later = [args for name, args in _instructions()[position + 1 :] if name == "RUN"]
    assert any(re.search(r"gitleaks\.py[\"']?\s+install\b", args) for args in later), (
        "Gitleaks isn't installed as pwuser"
    )
    runs = [args for name, args in _instructions() if name == "RUN"]
    assert any(re.search(r"\b(userdel|deluser)\b[^&;|]*\subuntu\b", args) for args in runs), (
        "Ubuntu's own user still holds UID 1000"
    )


def test_only_the_gitleaks_script_enters_the_build_context() -> None:
    """The ignore file lists what may enter, so no credential file reaches the daemon or an image layer."""
    lines = [line.strip() for line in _code(_text(".dockerignore")).splitlines() if line.strip()]

    assert lines == ["*", "!tools/gitleaks.py"]
    assert not (REPO_ROOT / "docker" / "Dockerfile.dockerignore").exists(), "it would replace the root allowlist"


def test_the_devcontainer_is_the_runner_image_as_the_same_user() -> None:
    """The devcontainer builds docker/Dockerfile, sets itself up and runs nothing on the host."""
    config = _devcontainer()

    folder = REPO_ROOT / ".devcontainer"
    assert (folder / config["build"]["dockerfile"]).resolve() == REPO_ROOT / DOCKERFILE
    assert (folder / config["build"]["context"]).resolve() == REPO_ROOT
    assert not {"image", "dockerComposeFile"} & set(config)
    assert config["remoteUser"] == _last_user()[1] == "pwuser"
    assert config["init"] is True
    assert "--ipc=host" in config["runArgs"]
    command = config["postCreateCommand"]
    assert "just setup" in (" ".join(command) if isinstance(command, list) else json.dumps(command))
    others = [json.loads(p.read_text(encoding="utf-8")) for p in folder.rglob("devcontainer.json")]
    assert all("initializeCommand" not in c for c in others), "initializeCommand runs on the host"


def test_the_devcontainer_keeps_its_python_environment_outside_the_checkout() -> None:
    """The checkout is shared with the host, whose .venv the container must not rebuild."""
    config = _devcontainer()

    assert config["containerEnv"]["UV_PROJECT_ENVIRONMENT"] == ENVIRONMENT
    assert not {"workspaceFolder", "workspaceMount"} & set(config)  # the checkout stays under /workspaces
    path = config["remoteEnv"]["PATH"].replace("${containerEnv:UV_PROJECT_ENVIRONMENT}", ENVIRONMENT)
    entries = path.replace("${containerEnv:PATH}", "INHERITED").split(":")
    assert "INHERITED" in entries, f"PATH loses the container's own folders: {path}"
    assert f"{ENVIRONMENT}/bin" in entries[entries.index("INHERITED") + 1 :]


def test_only_the_devcontainer_says_it_is_the_devcontainer() -> None:
    """`just setup` trusts the marker, so neither the image, which CI runs, nor the justfile may set it."""
    assert _devcontainer()["containerEnv"][MARKER] == "1"

    env = " ".join(args for name, args in _instructions() if name == "ENV")
    assert MARKER not in _code(_text(DOCKERFILE))
    assert "UV_PROJECT_ENVIRONMENT" not in _code(_text(DOCKERFILE))
    assert "qa-template/.venv" not in env
    assert not re.search(rf"{MARKER}\s*:?=(?!=|~)", _code(_text("justfile")))


PREK_HOOK = """#!/bin/sh
# File generated by prek: https://github.com/j178/prek
# ID: 182c10f181da4464a3eec51b83331688

HERE="$(cd "$(dirname "$0")" && pwd)"
PREK=/somewhere/else/.venv/bin/prek

if [ ! -x "$PREK" ]; then
    PREK="prek"
fi

exec "$PREK" hook-impl --hook-dir="$HERE" --script-version=4 --hook-type=pre-commit {config}-- "$@"
"""
OURS = PREK_HOOK.format(config="--config=.pre-commit-config.yaml ")
OTHER_HOOKS = {
    "no hook": None,
    "an empty hook": "",
    "husky's hook": '#!/usr/bin/env sh\n. "$(dirname -- "$0")/_/husky.sh"\n\nnpm test\n',
    "pre-commit's hook": (
        "#!/usr/bin/env bash\n# File generated by pre-commit: https://pre-commit.com\n"
        "ARGS=(hook-impl --config=.pre-commit-config.yaml --hook-type=pre-commit)\n"
    ),
    "prek without a config": PREK_HOOK.format(config=""),
    "prek with another config": PREK_HOOK.format(config="--config=other.yaml "),
    "prek with a config that only starts like ours": PREK_HOOK.format(config="--config=.pre-commit-config.yaml.bak "),
}


def _setup_commands(root: Path, hook: str | None, extra: dict[str, str]) -> list[str]:
    """What `just setup` would run in a copy of the justfile whose repository has this pre-commit hook."""
    root.mkdir()
    shutil.copy2(REPO_ROOT / "justfile", root / "justfile")
    dropped = (MARKER, "UV_PROJECT_ENVIRONMENT")
    env = {k: v for k, v in os.environ.items() if k not in dropped and not k.startswith("GIT_")}
    subprocess.run(["git", "init", "-q"], cwd=root, env=env, capture_output=True, check=True, timeout=60)
    if hook is not None:
        (root / ".git" / "hooks" / "pre-commit").write_text(hook, encoding="utf-8")
        (root / ".git" / "hooks" / "pre-commit").chmod(0o755)
    result = subprocess.run(
        ["just", "--dry-run", "setup"],
        cwd=root,
        env={**env, **extra},
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    commands = [line.strip() for line in result.stderr.splitlines()]
    assert GITLEAKS_LINE in commands, result.stderr
    return commands


def test_just_setup_keeps_the_shared_hook_only_in_the_devcontainer(tmp_path: Path) -> None:
    """The container leaves the host's prek hook in place; everywhere else `just setup` installs the hook."""
    inside = {MARKER: "1", "UV_PROJECT_ENVIRONMENT": ENVIRONMENT}

    kept = _setup_commands(tmp_path / "container", OURS, inside)

    installs = [c for c in kept if re.search(r"(^|&&|\|\||;)\s*(uv run (--no-sync )?)?prek\s+install\b", c)]
    assert installs == [], "the container would write its own path into the hook the host uses"
    cases: dict[str, tuple[str | None, dict[str, str]]] = {
        "outside the container": (OURS, {}),
        "a shell with UV_PROJECT_ENVIRONMENT set": (OURS, {"UV_PROJECT_ENVIRONMENT": str(tmp_path / "env")}),
        "the marker with another value": (OURS, {MARKER: "0"}),
        **{f"in the container, {name}": (hook, inside) for name, hook in OTHER_HOOKS.items()},
    }
    for k, (name, (hook, extra)) in enumerate(cases.items()):
        assert INSTALL_LINE in _setup_commands(tmp_path / f"case-{k}", hook, extra), f"no hook is installed: {name}"


def _trigger_paths(workflow: str, trigger: str) -> list[str]:
    """The `paths` filter of one trigger, also when it is written once with a YAML anchor and reused."""
    block = re.search(rf"(?m)^( +){trigger}:.*\n((?:\1 +.*\n|\s*\n)*)", workflow)
    assert block, f"the workflow doesn't run on {trigger}"
    body = block.group(2)
    paths = re.search(r"(?m)^( +)paths:[ \t]*(.*)\n?((?:\1[ \t]*- .*\n?)*)", body)
    assert paths, f"{trigger} has no paths filter"
    value, items = paths.group(2), paths.group(3)
    if alias := re.match(r"\*(\S+)", value):
        anchored = re.search(rf"(?m)^( +)paths:[ \t]*&{alias.group(1)}[ \t]*(.*)\n((?:\1[ \t]*- .*\n)*)", workflow)
        assert anchored, f"no anchor {alias.group(1)}"
        value, items = anchored.group(2), anchored.group(3)
    found = value.strip("[] ").split(",") if value.startswith("[") else re.findall(r"- +(.*)", items)
    return [p.split(" #")[0].strip().strip("\"'") for p in found]


def test_ci_builds_the_image_when_what_it_depends_on_changes() -> None:
    """Pull requests and main run docker/check.sh, with a time limit, read-only rights and no image push."""
    workflow = _workflow()

    assert re.search(r"\bdocker/check\.sh\b", workflow.split("steps:", 1)[-1])
    for trigger in ("pull_request", "push"):
        paths = _trigger_paths(workflow + "\n", trigger)
        for changed in (
            DOCKERFILE,
            CHECK_SCRIPT,
            ".dockerignore",
            "tools/gitleaks.py",
            "package.json",
            "package-lock.json",
            ".npmrc",
            ".python-version",
        ):
            assert any(fnmatch(changed, p) for p in paths), f"{trigger} doesn't run when {changed} changes"
    assert re.search(r"\bbranches:\s*(\[\s*main\s*\]|\n\s*- main\b)", workflow)
    assert re.search(r"(?m)^permissions:\s*\n\s+contents: read\s*\n(?!\s+\S+: write)", workflow)
    assert ": write" not in workflow
    assert re.search(r"(?m)^\s+timeout-minutes: \d+", workflow)
    assert re.search(r"cancel-in-progress: \$\{\{ github\.event_name == 'pull_request' \}\}", workflow)
    assert not re.search(r"\bdocker\s+push\b|--push\b|\bpush: true\b", workflow)
    assert re.findall(r"(?m)^\s+group: (.*)$", workflow) == [
        "runner-image-${{ github.event_name == 'pull_request' && github.ref || github.run_id }}"
    ], "outside a pull request each run needs its own group, or GitHub drops a waiting run on main for a newer one"


def test_the_new_workflow_uses_only_the_pinned_checkout_without_credentials() -> None:
    """Section 16: actions are pinned by full SHA, and the checkout leaves no token behind for later steps."""
    workflow = _workflow()

    used = re.findall(r"\buses:\s*(\S+)", workflow)

    assert used, "the workflow checks nothing out"
    assert [u for u in used if not re.fullmatch(r"actions/checkout@[0-9a-f]{40}", u)] == []
    assert len(re.findall(r"persist-credentials: false\b", workflow)) == len(used)


def test_ci_plants_credential_files_before_the_check() -> None:
    """The build context's exclusion is tried with dummy credential files in CI's own checkout."""
    steps = _workflow().split("steps:", 1)[-1]

    check = steps.find("docker/check.sh")

    assert check >= 0, "the workflow doesn't run docker/check.sh"
    for planted in (r"(?<![\w.])\.env(?![\w.])", r"(?<![\w.])\.env\.local\b", r"(?<![\w.])secrets/\S"):
        found = re.search(planted, steps)
        assert found, f"the workflow plants no file matching {planted}"
        assert found.start() < check, f"{found.group(0)} is planted after the check ran"


def test_the_check_script_never_touches_credential_files() -> None:
    """check.sh also runs on people's machines, where .env files and secrets/ are real, so it names none of them.

    Neither does the script it mounts into the image.
    """
    for name in (CHECK_SCRIPT, "docker/in-image-checks.sh"):
        script = _code(_text(name))

        assert re.findall(r"(?<![\w.])\.env\b|\bsecrets\b", script) == [], name


def test_no_echo_in_the_check_script_hides_a_failing_command() -> None:
    """echo's exit status wins over that of a command inside it, so `set -e` never sees that command fail.

    Both check.sh and the script that runs inside the image are read.
    """
    for name in (CHECK_SCRIPT, "docker/in-image-checks.sh"):
        script = _code(_text(name)).replace("\\\n", " ")

        lines = [re.sub(r"\s#[^\"']*$", "", line).strip() for line in script.splitlines()]

        assert [line for line in lines if re.search(r"(?<![\w-])echo(?![\w-]).*\$\(", line)] == [], name


def test_the_check_scripts_hold_no_heredoc() -> None:
    """macOS's bash 3.2 ends `$(...)` at an unpaired `)` in a heredoc, such as that of a `case` pattern.

    It then can't parse the script. Neither check script holds a heredoc at all; `<<<` is fine.
    """
    for name in (CHECK_SCRIPT, "docker/in-image-checks.sh"):
        script = _code(_text(name))

        assert re.findall(r"(?<!<)<<(?!<)-?[ \t]*\\?[\"']?[A-Za-z_]\w*", script) == [], name


def test_ci_parses_both_check_scripts_with_macos_bash_before_it_runs_them() -> None:
    """CI asks bash 3.2, the version macOS ships, whether it can read each script, before check.sh runs.

    Each script gets a command of its own, as `bash -n a b` reads only a. The image is pinned by digest and sees the
    scripts read-only.
    """
    workflow = _workflow()
    steps = workflow.split("steps:", 1)[-1].replace("\\\n", " ")
    check = re.search(r"\bbash docker/check\.sh\b", steps)
    assert check, "the workflow doesn't run bash docker/check.sh"
    commands = re.split(r"\n|&&|;", steps[: check.start()])
    pinned = r"bash:3\.2@sha256:[0-9a-f]{64}"
    read_only = r":/d:ro\b|(?=.*\b(target|dst|destination)=/d\b)(?=.*\breadonly\b)"

    for script in ("/d/check.sh", "/d/in-image-checks.sh"):
        parses = [c for c in commands if re.search(rf"\bbash -n [\"']?{re.escape(script)}(?![\w./-])", c)]

        assert parses, f"no command runs `bash -n {script}` before check.sh"
        for command in parses:
            assert re.search(r"\bdocker\s+run\b", command), command
            assert re.search(rf"(?<![\w.-]){pinned}(?![0-9a-f])", command), f"not in bash 3.2 by digest: {command}"
            assert re.search(read_only, command), f"/d isn't mounted read-only: {command}"
            assert "||" not in command, f"a failure would be swallowed: {command}"
    references = re.findall(r"(?<![\w.-])bash:\d[\w.-]*(?:@sha256:\w*)?", workflow)
    assert [r for r in references if not re.fullmatch(pinned, r)] == []


needs_bash = pytest.mark.skipif(sys.platform == "win32", reason="docker/check.sh needs bash (P0-12)")

SUCCESS = "The runner image works."
BUILD = ["build", "--file", DOCKERFILE]
FAKE_DOCKER = """#!{python}
import json
import sys
from pathlib import Path

args = sys.argv[1:]
with open({log!r}, "a", encoding="utf-8") as log:
    log.write(json.dumps(args) + "\\n")
if "-" in args:
    sys.stdin.read()  # the Dockerfile of the context export comes through a pipe
for arg in args:
    if "type=local,dest=" in arg:  # the context export: hand back the one file that may be in it
        script = Path(arg.partition("dest=")[2]) / "tools" / "gitleaks.py"
        script.parent.mkdir(parents=True)
        script.touch()
        sys.exit(0)
broken = {{"build": args[0] == "build" and "docker/Dockerfile" in args, "run": args[0] == "run"}}
sys.exit(int(broken.get({failing!r}, False)))
"""


def _run_check_script(tmp_path: Path, failing: str = "") -> tuple[subprocess.CompletedProcess[str], list[list[str]]]:
    """Run the repository's docker/check.sh on a copy of what it reads, with a stand-in `docker` first on PATH.

    The stand-in answers the context export and succeeds, except for the image build or `docker run` when `failing`
    names it. Returns the script's result and the arguments of every `docker` call.
    """
    checkout = tmp_path / "checkout"
    read = (CHECK_SCRIPT, DOCKERFILE, ".dockerignore", "tools/gitleaks.py", ".python-version")
    for name in (*read, "package.json", "package-lock.json", ".npmrc"):
        assert (REPO_ROOT / name).is_file(), f"{name} does not exist"
        (checkout / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO_ROOT / name, checkout / name)
    log = tmp_path / "docker.log"
    fake = tmp_path / "bin" / "docker"
    fake.parent.mkdir()
    fake.write_text(FAKE_DOCKER.format(python=sys.executable, log=str(log), failing=failing), encoding="utf-8")
    fake.chmod(0o755)
    (tmp_path / "tmp").mkdir()
    env = {**os.environ, "PATH": f"{fake.parent}{os.pathsep}{os.environ['PATH']}", "TMPDIR": str(tmp_path / "tmp")}
    result = subprocess.run(
        ["bash", CHECK_SCRIPT], cwd=checkout, env=env, capture_output=True, text=True, check=False, timeout=120
    )
    calls = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()] if log.is_file() else []
    return result, calls


@needs_bash
def test_the_check_script_fails_when_the_image_does_not_build(tmp_path: Path) -> None:
    """A proof that passes although the build failed proves nothing, and there is then no image to run."""
    result, calls = _run_check_script(tmp_path, failing="build")

    output = result.stdout + result.stderr
    assert any(call[:3] == BUILD for call in calls), f"the image was never built:\n{output}"
    assert result.returncode != 0, output
    assert [call for call in calls if call[0] == "run"] == []
    assert SUCCESS not in output


@needs_bash
def test_the_check_script_fails_when_the_image_does_not_run(tmp_path: Path) -> None:
    """The image builds but its checks fail inside it, so the script fails too."""
    result, calls = _run_check_script(tmp_path, failing="run")

    output = result.stdout + result.stderr
    assert any(call[:3] == BUILD for call in calls), f"the image was never built:\n{output}"
    assert any(call[0] == "run" for call in calls), f"the image never ran:\n{output}"
    assert result.returncode != 0, output
    assert SUCCESS not in output


@needs_bash
def test_the_check_script_succeeds_after_asking_just_its_version_in_the_image(tmp_path: Path) -> None:
    """When docker succeeds throughout, the script runs `just --version` in the image and says that it works.

    The checks run inside the image come from docker/in-image-checks.sh, which the image sees read-only.
    """
    result, calls = _run_check_script(tmp_path)

    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert SUCCESS in output
    mount = f"{tmp_path / 'checkout'}/docker/in-image-checks.sh:/check/in-image-checks.sh:ro"
    runs = [call for call in calls if call[0] == "run"]
    checking = [call for call in runs if call[-2:] == ["bash", "/check/in-image-checks.sh"]]
    assert checking, f"no `docker run` runs `bash /check/in-image-checks.sh`: {calls}"
    assert any(mount in (arg.removeprefix("--volume=") for arg in call) for call in checking), checking
    assert "just --version" in _code(_text("docker/in-image-checks.sh"))
