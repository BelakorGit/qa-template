"""P0-10: the qakit command line, `doctor` and `config show` (sections 14 and 7).

Each test runs `python -m qakit.cli` in a process of its own, in a temporary project, with no QAKIT__ variable
inherited from the machine, and reads what was really printed. Every secret here is made up.
"""

from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
import sys
import sysconfig
from collections.abc import Mapping
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]

SHOP = """\
[apps.shop]
base_url = "http://shop.example.test"
api_url = "http://shop.example.test/api"
"""

BASE_URL = "QAKIT__APPS__SHOP__BASE_URL"
ADMIN_VARIABLE = "QAKIT__ACCOUNTS__ADMIN__PASSWORD"

REFERENCE_NAME = "fake-admin-password-name"
REFERENCE = f"secret://{REFERENCE_NAME}"
FAKE_VALUE = "fake-plaintext-value-123"

# One line of `config show`: <dotted.path> = <value>  [<origin>]
VALUE_LINE = re.compile(r"^(\S+) = (.*)  \[(.+)\]$", re.MULTILINE)


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A project folder that holds one complete app in config/base.toml."""
    folder = tmp_path.resolve() / "project"
    write(folder, "config/base.toml", SHOP)
    return folder


def write(folder: Path, name: str, content: str | bytes) -> None:
    """Write a file below a folder."""
    target = folder / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content if isinstance(content, bytes) else content.encode())


def clean_env(extra: Mapping[str, str] | None = None) -> dict[str, str]:
    """This process's environment without any QAKIT__ variable, in any letter case, then `extra` in its order."""
    env = {name: value for name, value in os.environ.items() if not name.upper().startswith("QAKIT__")}
    env["PYTHONIOENCODING"] = "utf-8"
    env.update(extra or {})
    return env


def run(command: list[str], cwd: Path, env: Mapping[str, str]) -> subprocess.CompletedProcess[str]:
    """Run a command and keep what it printed."""
    return subprocess.run(
        command, check=False, cwd=cwd, env=dict(env), capture_output=True, encoding="utf-8", timeout=60
    )


def qakit(cwd: Path, *args: str, env: Mapping[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    """Run the command line with the Python of these tests."""
    return run([sys.executable, "-m", "qakit.cli", *args], cwd, clean_env(env))


def config_show(cwd: Path, env: Mapping[str, str] | None = None) -> dict[str, tuple[str, str]]:
    """The values `config show` prints, each as path -> (value, origin); it must exit 0."""
    result = qakit(cwd, "config", "show", env=env)
    assert result.returncode == 0, result.stdout + result.stderr
    return {path: (value, origin) for path, value, origin in VALUE_LINE.findall(result.stdout)}


def lines_with(output: str, word: str) -> list[str]:
    """The lines of the output that hold `word` as a whole word."""
    return [line for line in output.splitlines() if re.search(rf"\b{re.escape(word)}\b", line)]


def names_the_folder(output: str, folder: Path) -> bool:
    """Whether the output names this folder itself, and not only a path below it."""
    return re.search(rf"{re.escape(str(folder))}(?![\\/\w])", output) is not None


def uv_version() -> str:
    """The version of the uv that is on PATH."""
    uv = shutil.which("uv")
    assert uv is not None, "these tests need uv on PATH"
    return run([uv, "--version"], REPO_ROOT, clean_env()).stdout.split()[1]


def assert_reported_ok(output: str, *versions: str) -> None:
    """Each version stands on a line of a check that passed."""
    passed = lines_with(output, "ok")
    for version in versions:
        assert any(version in line for line in passed), output


def variables_named(origin: str, layer: str) -> set[str]:
    """The variables an origin such as `environment: A, B` names."""
    assert origin.startswith(f"{layer}: "), origin
    return set(origin.removeprefix(f"{layer}: ").split(", "))


def set_in(project: Path, layer: str, variables: Mapping[str, str]) -> dict[str, str]:
    """Set the variables, in their order, in the environment or in .env; returns what the process gets."""
    if layer == ".env":
        write(project, ".env", "".join(f"{name}='{value}'\n" for name, value in variables.items()))
        return {}
    return dict(variables)


# doctor


def test_doctor_passes_on_a_fresh_setup(tmp_path: Path) -> None:
    """With the repository's own config/ and no .env, doctor exits 0 and reports settings, Python and uv."""
    project = tmp_path.resolve() / "fresh"
    shutil.copytree(REPO_ROOT / "config", project / "config")

    result = qakit(project, "doctor")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "FAILED" not in result.stdout
    assert any("local" in line and "shop" in line for line in lines_with(result.stdout, "ok")), result.stdout
    assert_reported_ok(result.stdout, platform.python_version(), uv_version())
    assert names_the_folder(result.stdout, project)


def test_doctor_names_the_variable_of_a_broken_setting(project: Path) -> None:
    """A bad URL fails doctor, which names the variable to fix and still reports both versions."""
    result = qakit(project, "doctor", env={BASE_URL: "not-a-url"})

    assert result.returncode == 1, result.stdout + result.stderr
    assert BASE_URL in result.stdout, result.stdout + result.stderr
    assert "FAILED" in result.stdout
    assert_reported_ok(result.stdout, platform.python_version(), uv_version())


def test_doctor_reads_the_project_dotenv_from_a_subfolder(project: Path) -> None:
    """A bad value only in the root .env fails doctor when it is started from a folder below."""
    write(project, ".env", f"{BASE_URL}=not-a-url\n")
    below = project / "tests" / "ui"
    below.mkdir(parents=True)

    result = qakit(below, "doctor")

    assert result.returncode == 1, result.stdout + result.stderr
    assert BASE_URL in result.stdout, result.stdout + result.stderr
    assert "FAILED" in result.stdout
    assert names_the_folder(result.stdout, project)


@pytest.mark.parametrize(
    ("name", "content"),
    [
        pytest.param("config/base.toml", f'{SHOP}password = "{FAKE_VALUE}\n'.encode(), id="malformed-base-toml"),
        pytest.param("config/envs/local.toml", f'password = "{FAKE_VALUE}\n'.encode(), id="malformed-env-toml"),
        pytest.param("config/base.toml", f"{SHOP}# {FAKE_VALUE} ".encode() + b"\xff\n", id="base-toml-not-utf8"),
        pytest.param(".env", f"# {FAKE_VALUE} ".encode() + b"\xff\n", id="dotenv-not-utf8"),
    ],
)
def test_doctor_names_a_file_it_cannot_read(project: Path, name: str, content: bytes) -> None:
    """A file that is malformed or isn't UTF-8 fails doctor by name, with no traceback and none of its text."""
    write(project, name, content)

    result = qakit(project, "doctor")

    output = result.stdout + result.stderr
    assert result.returncode == 1, output
    assert name in result.stdout, output
    assert "FAILED" in result.stdout
    assert_reported_ok(result.stdout, platform.python_version(), uv_version())
    assert "Traceback" not in output
    assert FAKE_VALUE not in output


def fake_failing_uv(folder: Path) -> None:
    """Put a `uv` into the folder that exits non-zero whatever it is asked."""
    if sys.platform == "win32":
        # Windows starts only a real program by the bare name `uv`; where.exe refuses the option --version.
        shutil.copy(Path(os.environ["SYSTEMROOT"]) / "System32" / "where.exe", folder / "uv.exe")
    else:
        write(folder, "uv", "#!/bin/sh\nexit 3\n")
        (folder / "uv").chmod(0o755)


@pytest.mark.parametrize("uv", ["missing", "failing"])
def test_doctor_fails_without_a_working_uv(project: Path, tmp_path: Path, uv: str) -> None:
    """With no uv on PATH, or one that exits non-zero, doctor fails that check and finishes the others."""
    path = tmp_path / "bin"
    path.mkdir()
    if uv == "failing":
        fake_failing_uv(path)
    env = clean_env({"PATH": str(path)})
    env.pop("UV", None)  # `uv run` leaves the path of uv here

    result = run([sys.executable, "-m", "qakit.cli", "doctor"], project, env)

    output = result.stdout + result.stderr
    assert result.returncode == 1, output
    assert any("FAILED" in line for line in lines_with(result.stdout, "uv")), output
    assert_reported_ok(result.stdout, platform.python_version())
    assert any("shop" in line for line in lines_with(result.stdout, "ok")), output
    assert "Traceback" not in output


# config show


@pytest.mark.parametrize("start", [".", "tests/ui"], ids=["from-the-root", "from-a-subfolder"])
def test_config_show_names_the_source_of_each_value(project: Path, start: str) -> None:
    """Each value comes from the highest layer that sets it, and its line says which one that was."""

    def urls(layer: str, *names: str) -> str:
        return "".join(f'{name} = "http://{layer}.example.test/{name}"\n' for name in names)

    write(
        project,
        "config/base.toml",
        f"allow_load = true\n[apps.shop]\n{urls('base', 'base_url', 'api_url', 'openapi_url')}",
    )
    write(project, "config/envs/local.toml", f"[apps.shop]\n{urls('envtoml', 'base_url', 'api_url', 'openapi_url')}")
    write(
        project,
        ".env",
        f"{BASE_URL}=http://dotenv.example.test/base_url\n"
        "QAKIT__APPS__SHOP__API_URL=http://dotenv.example.test/api_url\n",
    )
    cwd = project / start
    cwd.mkdir(parents=True, exist_ok=True)

    result = qakit(cwd, "config", "show", env={BASE_URL: "http://environment.example.test/base_url"})

    assert result.returncode == 0, result.stdout + result.stderr
    shown = {path: (value, origin) for path, value, origin in VALUE_LINE.findall(result.stdout)}
    assert {path: origin for path, (_, origin) in shown.items() if path.startswith(("apps.", "allow_load"))} == {
        "apps.shop.base_url": f"environment: {BASE_URL}",
        "apps.shop.api_url": ".env: QAKIT__APPS__SHOP__API_URL",
        "apps.shop.openapi_url": "config/envs/local.toml",
        "allow_load": "config/base.toml",
    }
    assert "http://environment.example.test/base_url" in shown["apps.shop.base_url"][0]
    assert "http://dotenv.example.test/api_url" in shown["apps.shop.api_url"][0]
    assert "http://envtoml.example.test/openapi_url" in shown["apps.shop.openapi_url"][0]
    assert shown["allow_load"][0].lower() == "true"
    assert shown["allow_dast"][0].lower() == "false"
    assert shown["allow_dast"][1] == "default"
    assert shown["env"] == ("local", "default")
    assert names_the_folder(result.stdout, project)


@pytest.mark.parametrize("layer", ["environment", ".env"])
def test_config_show_names_the_json_variable_that_holds_a_value(project: Path, layer: str) -> None:
    """A longer variable that doesn't hold a value isn't named as its origin."""
    env = set_in(
        project,
        layer,
        {
            "QAKIT__APPS": '{"shop": {"base_url": "http://outer.example.test"}}',
            "QAKIT__APPS__SHOP": '{"api_url": "http://inner.example.test/api"}',
        },
    )

    shown = config_show(project, env)

    assert shown["apps.shop.base_url"] == ("http://outer.example.test/", f"{layer}: QAKIT__APPS")
    assert shown["apps.shop.api_url"] == ("http://inner.example.test/api", f"{layer}: QAKIT__APPS__SHOP")


BY_VARIABLE = {
    "QAKIT__APPS__SHOP": "http://from-json.example.test/",
    BASE_URL: "http://from-full-path.example.test/",
}


def two_variables(order: str) -> dict[str, str]:
    """One base URL in a JSON variable and another in the full-path variable, in the given order."""
    variables = {
        "QAKIT__APPS__SHOP": f'{{"base_url": "{BY_VARIABLE["QAKIT__APPS__SHOP"]}"}}',
        BASE_URL: BY_VARIABLE[BASE_URL],
    }
    return variables if order == "json-first" else dict(reversed(variables.items()))


@pytest.mark.parametrize("order", ["json-first", "full-path-first"])
@pytest.mark.parametrize("layer", ["environment", ".env"])
def test_config_show_names_the_variable_whose_url_won(project: Path, layer: str, order: str) -> None:
    """Of two variables with different URLs, the one named is the one whose URL is shown."""
    env = set_in(project, layer, two_variables(order))

    value, origin = config_show(project, env)["apps.shop.base_url"]

    named = variables_named(origin, layer)
    assert len(named) == 1, origin
    assert value == BY_VARIABLE[named.pop()]


def test_each_order_of_the_dotenv_file_has_its_own_winner(project: Path) -> None:
    """Swapping the two lines of .env changes which variable is named."""
    winners = []
    for order in ("json-first", "full-path-first"):
        set_in(project, ".env", two_variables(order))
        winners.append(config_show(project)["apps.shop.base_url"][1])

    assert sorted(winners) == sorted([".env: QAKIT__APPS__SHOP", f".env: {BASE_URL}"])


@pytest.mark.parametrize("layer", ["environment", ".env"])
def test_config_show_names_both_variables_that_hold_the_value(project: Path, layer: str) -> None:
    """With the same URL in a JSON variable and the full-path variable, the origin names both."""
    url = "http://both.example.test/"
    env = set_in(project, layer, {"QAKIT__APPS__SHOP": f'{{"base_url": "{url}"}}', BASE_URL: url})

    value, origin = config_show(project, env)["apps.shop.base_url"]

    assert value == url
    assert variables_named(origin, layer) == {"QAKIT__APPS__SHOP", BASE_URL}


@pytest.mark.parametrize("layer", ["toml", ".env", "environment"])
def test_config_show_masks_a_password(project: Path, layer: str) -> None:
    """A password prints as ***, with its origin, and its secret:// reference appears nowhere."""
    account = '[accounts.admin]\nusername = "admin-user"\n'
    env: dict[str, str] = {}
    if layer == "toml":
        account += f'password = "{REFERENCE}"\n'
        origin = "config/base.toml"
    else:
        env = set_in(project, layer, {ADMIN_VARIABLE: REFERENCE})
        origin = f"{layer}: {ADMIN_VARIABLE}"
    write(project, "config/base.toml", SHOP + account)

    result = qakit(project, "config", "show", env=env)

    assert result.returncode == 0, result.stdout + result.stderr
    assert f"accounts.admin.password = ***  [{origin}]" in result.stdout.splitlines(), result.stdout
    assert "admin-user" in result.stdout
    assert REFERENCE_NAME not in result.stdout + result.stderr


def test_config_show_masks_a_token_in_a_url(project: Path) -> None:
    """The token in a URL's query is masked."""
    write(project, "config/base.toml", f'{SHOP}openapi_url = "http://shop.example.test/spec?token={FAKE_VALUE}"\n')

    result = qakit(project, "config", "show")

    assert result.returncode == 0, result.stdout + result.stderr
    shown = {path: value for path, value, _ in VALUE_LINE.findall(result.stdout)}
    assert "***" in shown["apps.shop.openapi_url"], result.stdout
    assert FAKE_VALUE not in result.stdout + result.stderr


def test_config_show_lists_an_empty_mapping(project: Path) -> None:
    """With no account set, accounts still has its line."""
    result = qakit(project, "config", "show")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "accounts = {}  [default]" in result.stdout.splitlines(), result.stdout


def test_config_show_escapes_what_the_output_cannot_encode(project: Path) -> None:
    """In an ASCII pipe an account name with an accent comes out escaped, and the command succeeds."""
    account = f'[accounts."zo\u00e9"]\nusername = "zo\u00e9"\npassword = "{REFERENCE}"\n'
    write(project, "config/base.toml", SHOP + account)

    shown = config_show(project, {"PYTHONIOENCODING": "ascii"})

    assert r"zo\xe9" in shown[r"accounts.zo\xe9.username"][0]


def test_config_show_uses_the_environment_file_that_dotenv_chooses(project: Path) -> None:
    """QAKIT__ENV=staging in .env makes config/envs/staging.toml the origin of the flags."""
    write(project, "config/envs/staging.toml", "allow_destructive = true\nallow_load = true\nallow_dast = true\n")
    write(project, ".env", "QAKIT__ENV=staging\n")

    shown = config_show(project)

    assert shown["env"] == ("staging", ".env: QAKIT__ENV")
    flags = ("allow_destructive", "allow_load", "allow_dast")
    assert {flag: shown[flag][1] for flag in flags} == dict.fromkeys(flags, "config/envs/staging.toml")


@pytest.mark.parametrize(
    ("variable", "value"),
    [
        pytest.param(BASE_URL, "not-a-url", id="bad-url"),
        pytest.param(ADMIN_VARIABLE, FAKE_VALUE, id="plaintext-password"),
    ],
)
def test_config_show_stops_on_broken_settings(project: Path, variable: str, value: str) -> None:
    """Settings that don't load print the variable to fix on stderr, and no values."""
    write(project, "config/base.toml", f'{SHOP}[accounts.admin]\nusername = "admin-user"\n')
    env = {ADMIN_VARIABLE: REFERENCE, variable: value}

    result = qakit(project, "config", "show", env=env)

    output = result.stdout + result.stderr
    assert result.returncode == 1, output
    assert variable in result.stderr, output
    assert not VALUE_LINE.findall(result.stdout), output
    assert "Traceback" not in output
    assert FAKE_VALUE not in output


# The console script


def test_the_qakit_script_lists_both_commands(tmp_path: Path) -> None:
    """Installing qakit puts a `qakit` command next to Python, and its help names doctor and config."""
    script = Path(sysconfig.get_path("scripts")) / ("qakit.exe" if sys.platform == "win32" else "qakit")
    assert script.is_file(), f"no console script at {script}"

    result = run([str(script), "--help"], tmp_path, clean_env())

    assert result.returncode == 0, result.stdout + result.stderr
    assert "doctor" in result.stdout
    assert "config" in result.stdout
