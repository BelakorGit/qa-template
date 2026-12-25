"""What a run knows about itself: its settings, its ID, and the context on its log lines."""

from collections.abc import Generator
from contextlib import chdir
from uuid import uuid4

import pytest

from qakit.config import ConfigError, Settings, load_settings
from qakit.observability import configure_logging, log_context

SETTINGS = pytest.StashKey[Settings]()

_MAIN_PROCESS = "main"


def pytest_addoption(parser: pytest.Parser) -> None:
    """Add the options of a run. `--env` beats every other source of the environment (section 7)."""
    group = parser.getgroup("qakit")
    group.addoption("--env", help="environment to test: local, dev, staging or prod")
    group.addoption("--run-id", help="ID of this run on every log line; generated if not given")
    group.addoption("--ci", action="store_true", help="write log lines as JSON, for CI")


@pytest.hookimpl(tryfirst=True)
def pytest_sessionstart(session: pytest.Session) -> None:
    """Set up logging and load the settings; missing or invalid ones stop the run before the first test."""
    config = session.config
    # Written back to the options, so that worker processes can be given the same ID.
    config.option.run_id = config.option.run_id or uuid4().hex[:12]
    configure_logging(run_id=config.option.run_id, worker=_MAIN_PROCESS, ci=config.option.ci)
    env = config.option.env
    try:
        with chdir(config.rootpath):  # settings files are relative, and pytest may be started in a subfolder
            # An empty --env, as an unset CI variable gives, is an invalid value and not a missing option.
            config.stash[SETTINGS] = load_settings(**({} if env is None else {"env": env}))
    except ConfigError as error:
        raise pytest.UsageError(str(error)) from None


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_protocol(item: pytest.Item) -> Generator[None, object, object]:
    """Name the test, with a correlation ID of its own, on every line logged from its setup to its teardown."""
    with log_context(test_id=item.nodeid, correlation_id=uuid4().hex):
        return (yield)
