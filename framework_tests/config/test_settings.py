"""P0-04: typed settings with layered sources and secret references (section 7).

Every test runs in tmp_path with its own config/ and .env, and with no QAKIT__ variable inherited from
the machine. qakit.config is imported by a fixture, so a missing package fails each test on its own.
Every password here is made up.
"""

from __future__ import annotations

import importlib
import os
import re
import shutil
import traceback
from pathlib import Path
from types import ModuleType

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]

# A complete app, so that a test fails only on what it changes itself.
SHOP = """\
[apps.shop]
base_url = "http://shop.example.test"
api_url = "http://shop.example.test/api"
"""

# The source layers of section 7, highest priority first; the model defaults sit below the last one.
LAYERS = ("override", "environment", "dotenv", "env-toml", "base-toml")

FAKE_VALUE = "fake-plaintext-value-123"
FAKE_URL = f"https://fake-user:{FAKE_VALUE}@shop.example.test"
REFERENCE = "secret://shop-admin-password"


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run in an empty folder with no QAKIT__ variable, in any letter case."""
    monkeypatch.chdir(tmp_path)
    for name in list(os.environ):
        if name.upper().startswith("QAKIT__"):
            monkeypatch.delenv(name)


@pytest.fixture
def config() -> ModuleType:
    """The package under test."""
    return importlib.import_module("qakit.config")


def write(path: str, text: str) -> None:
    """Write a file below the test's own folder."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def openapi_url(layer: str) -> str:
    """A URL that says which layer it came from."""
    return f"http://{layer}.example.test/openapi.json"


@pytest.mark.parametrize("winner", LAYERS)
def test_the_higher_layer_wins(config: ModuleType, monkeypatch: pytest.MonkeyPatch, winner: str) -> None:
    """A value set in one layer and in every layer below it comes from the highest of them."""
    present = LAYERS[LAYERS.index(winner) :]
    base = SHOP
    if "base-toml" in present:
        base += f'openapi_url = "{openapi_url("base-toml")}"\n'
    write("config/base.toml", base)
    if "env-toml" in present:
        write("config/envs/local.toml", f'[apps.shop]\nopenapi_url = "{openapi_url("env-toml")}"\n')
    if "dotenv" in present:
        write(".env", f"QAKIT__APPS__SHOP__OPENAPI_URL={openapi_url('dotenv')}\n")
    if "environment" in present:
        monkeypatch.setenv("QAKIT__APPS__SHOP__OPENAPI_URL", openapi_url("environment"))
    overrides = {"apps": {"shop": {"openapi_url": openapi_url("override")}}} if "override" in present else {}

    settings = config.load_settings(**overrides)

    assert str(settings.apps["shop"].openapi_url) == openapi_url(winner)


def test_the_two_toml_files_are_merged_deeply(config: ModuleType) -> None:
    """One app may take its web address from base.toml and its API address from the environment's file."""
    write("config/base.toml", '[apps.shop]\nbase_url = "http://base.example.test/web"\n')
    write("config/envs/local.toml", '[apps.shop]\napi_url = "http://local.example.test/api"\n')

    shop = config.load_settings().apps["shop"]

    assert str(shop.base_url) == "http://base.example.test/web"
    assert str(shop.api_url) == "http://local.example.test/api"


@pytest.mark.parametrize("chosen_by", ["override", "environment", "dotenv"])
def test_the_env_file_follows_the_highest_layer_that_sets_env(
    config: ModuleType, monkeypatch: pytest.MonkeyPatch, chosen_by: str
) -> None:
    """Choosing staging loads staging.toml and none of the flags of another environment's file.

    Where a lower layer can also set env, it says dev, which must lose.
    """
    write("config/base.toml", SHOP)
    write("config/envs/local.toml", "allow_destructive = true\n")
    write("config/envs/dev.toml", "allow_dast = true\n")
    write("config/envs/staging.toml", "allow_load = true\n")
    overrides = {}
    if chosen_by == "override":
        overrides = {"env": "staging"}
        monkeypatch.setenv("QAKIT__ENV", "dev")
    elif chosen_by == "environment":
        monkeypatch.setenv("QAKIT__ENV", "staging")
        write(".env", "QAKIT__ENV=dev\n")
    else:
        write(".env", "QAKIT__ENV=staging\n")

    settings = config.load_settings(**overrides)

    assert settings.env == "staging"
    assert (settings.allow_destructive, settings.allow_load, settings.allow_dast) == (False, True, False)


def test_a_cloud_source_loses_to_dotenv_and_beats_toml(config: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    """A secret store added by a cloud plugin ranks between the .env file and the TOML files."""

    def fake_cloud() -> dict[str, object]:
        return {"apps": {"shop": {"openapi_url": openapi_url("cloud"), "api_url": "http://cloud.example.test/api"}}}

    def fake_sources(settings_cls: type) -> tuple[object, ...]:
        return (fake_cloud,)

    sources = importlib.import_module("qakit.config.sources")
    settings_module = importlib.import_module("qakit.config.settings")
    monkeypatch.setattr(sources, "plugin_secret_sources", fake_sources)
    if hasattr(settings_module, "plugin_secret_sources"):
        monkeypatch.setattr(settings_module, "plugin_secret_sources", fake_sources)
    write("config/base.toml", f'{SHOP}openapi_url = "{openapi_url("toml")}"\n')
    write(".env", f"QAKIT__APPS__SHOP__OPENAPI_URL={openapi_url('dotenv')}\n")

    shop = config.load_settings().apps["shop"]

    assert str(shop.openapi_url) == openapi_url("dotenv")
    assert str(shop.api_url) == "http://cloud.example.test/api"


@pytest.mark.parametrize(
    ("env", "destructive", "load", "dast"),
    [
        ("local", True, False, False),
        ("dev", False, False, False),
        ("staging", True, True, True),
        ("prod", False, False, False),
    ],
)
def test_the_committed_config_sets_the_flags_of_each_environment(
    config: ModuleType, env: str, destructive: bool, load: bool, dast: bool
) -> None:
    """The repository's own TOML files allow in each environment only what section 7 allows there."""
    shutil.copytree(REPO_ROOT / "config", "config")
    apps = {"shop": {"base_url": "http://shop.example.test", "api_url": "http://shop.example.test/api"}}

    settings = config.load_settings(env=env, apps=apps)

    assert settings.env == env
    assert (settings.allow_destructive, settings.allow_load, settings.allow_dast) == (destructive, load, dast)


@pytest.mark.parametrize(
    ("base_toml", "environment", "variable"),
    [
        pytest.param(SHOP, {"QAKIT__ENV": "qa"}, "QAKIT__ENV", id="unknown-env"),
        pytest.param(
            SHOP,
            {"QAKIT__APPS__SHOP__BASE_URL": "not-a-url"},
            "QAKIT__APPS__SHOP__BASE_URL",
            id="bad-nested-url",
        ),
        pytest.param("", {}, "QAKIT__APPS", id="missing-apps"),
        pytest.param(
            '[apps.shop]\nbase_url = "http://shop.example.test"\n',
            {},
            "QAKIT__APPS__SHOP__API_URL",
            id="missing-api-url",
        ),
        pytest.param(SHOP, {"QAKIT__APPS": "{not json"}, "QAKIT__APPS", id="malformed-json"),
        pytest.param(f'allow_dast = "maybe"\n{SHOP}', {}, "QAKIT__ALLOW_DAST", id="bad-value-from-toml"),
        pytest.param(f'env = "staging"\n{SHOP}', {}, "QAKIT__ENV", id="env-set-in-base-toml"),
        pytest.param(
            f'{SHOP}[accounts.admin]\nusername = "admin"\n',
            {"QAKIT__ACCOUNTS__ADMIN__PASSWORD": FAKE_VALUE},
            "QAKIT__ACCOUNTS__ADMIN__PASSWORD",
            id="plaintext-password",
        ),
    ],
)
def test_an_invalid_setting_stops_loading_and_names_its_variable(
    config: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    base_toml: str,
    environment: dict[str, str],
    variable: str,
) -> None:
    """A wrong or missing value raises ConfigError, which names exactly the variable to set."""
    write("config/base.toml", base_toml)
    for name, value in environment.items():
        monkeypatch.setenv(name, value)

    with pytest.raises(config.ConfigError) as caught:
        config.load_settings()

    assert set(re.findall(r"QAKIT__\w+", str(caught.value))) == {variable}


@pytest.mark.parametrize("layer", ["environment", "toml"])
@pytest.mark.parametrize(
    ("variable", "toml"),
    [
        pytest.param(
            "QAKIT__ACCOUNTS__ADMIN__PASSWORD",
            f'[accounts.admin]\npassword = "{FAKE_VALUE}"\n',
            id="plaintext-password",
        ),
        pytest.param(
            "QAKIT__APPS__SHOP__BASE_URL",
            f'[apps.shop]\nbase_url = "{FAKE_URL}"\n',
            id="url-with-credentials",
        ),
    ],
)
def test_a_secret_value_is_never_shown(
    config: ModuleType, monkeypatch: pytest.MonkeyPatch, layer: str, variable: str, toml: str
) -> None:
    """Neither the loaded settings nor the error that refuses them prints a secret that was typed in."""
    write("config/base.toml", f'{SHOP}[accounts.admin]\nusername = "admin"\npassword = "{REFERENCE}"\n')
    if layer == "toml":
        write("config/envs/local.toml", toml)
    else:
        value = FAKE_URL if variable.endswith("BASE_URL") else FAKE_VALUE
        monkeypatch.setenv(variable, value)

    try:
        settings = config.load_settings()
    except config.ConfigError as error:
        shown = [repr(error), str(error), "".join(traceback.format_exception(error))]
    else:
        shown = [repr(settings), str(settings)]

    assert not [text for text in shown if FAKE_VALUE in text]


def test_a_secret_reference_is_kept_and_may_be_shown(config: ModuleType) -> None:
    """A secret:// password loads, gives the secret's name, and printing the settings shows the reference."""
    write("config/base.toml", f'{SHOP}[accounts.admin]\nusername = "admin"\npassword = "{REFERENCE}"\n')

    settings = config.load_settings()

    assert settings.accounts["admin"].password.name == "shop-admin-password"
    assert REFERENCE in repr(settings)


def test_the_error_for_malformed_json_keeps_no_copy_of_the_value(
    config: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A broken JSON value can hold a secret, so no earlier error that quotes it stays attached."""
    write("config/base.toml", SHOP)
    monkeypatch.setenv("QAKIT__APPS", f'{{"shop": {{"base_url": "{FAKE_URL}"')

    with pytest.raises(config.ConfigError) as caught:
        config.load_settings()

    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None
    assert FAKE_VALUE not in "".join(traceback.format_exception(caught.value))


@pytest.mark.parametrize("value", ["local", "prod"])
@pytest.mark.parametrize("chosen_by", ["option", "variable", "dotenv", "default"])
@pytest.mark.parametrize("place", ["base-toml", "env-toml", "secret-store"])
def test_env_outside_an_option_a_variable_or_dotenv_is_refused(
    config: ModuleType, monkeypatch: pytest.MonkeyPatch, place: str, chosen_by: str, value: str
) -> None:
    """`env` in a TOML file or a secret store stops loading, whatever chose the environment and whatever it says.

    The error says where `env` was found, names only QAKIT__ENV and doesn't quote the value.
    """

    class StandInStore:
        def __call__(self) -> dict[str, object]:
            return {"env": value}

    chosen = "local" if chosen_by == "default" else "staging"
    env_file = f"config/envs/{chosen}.toml"
    write("config/base.toml", SHOP)
    if place == "base-toml":
        label = "config/base.toml"
        write(label, f'env = "{value}"\n{SHOP}')
    elif place == "env-toml":
        label = env_file
        write(label, f'env = "{value}"\n')
    else:
        label = "secret store StandInStore"
        store = StandInStore()

        def stores(settings_cls: type) -> tuple[object, ...]:
            return (store,)

        for module in ("qakit.config.sources", "qakit.config.settings"):
            monkeypatch.setattr(importlib.import_module(module), "plugin_secret_sources", stores)
    overrides = {}
    if chosen_by == "option":
        overrides = {"env": chosen}
    elif chosen_by == "variable":
        monkeypatch.setenv("QAKIT__ENV", chosen)
    elif chosen_by == "dotenv":
        write(".env", f"QAKIT__ENV={chosen}\n")

    with pytest.raises(config.ConfigError) as caught:
        config.load_settings(**overrides)

    message = str(caught.value)
    assert label in message
    assert set(re.findall(r"QAKIT__\w+", message)) == {"QAKIT__ENV"}
    if value == "prod":
        assert value not in message


def test_env_set_in_two_places_names_both(config: ModuleType) -> None:
    """With `env` in base.toml and in the environment's file, one error names both files, so both get fixed."""
    write("config/base.toml", f'env = "local"\n{SHOP}')
    write("config/envs/local.toml", 'env = "local"\n')

    with pytest.raises(config.ConfigError) as caught:
        config.load_settings()

    message = str(caught.value)
    assert "config/base.toml" in message
    assert "config/envs/local.toml" in message
    assert set(re.findall(r"QAKIT__\w+", message)) == {"QAKIT__ENV"}
