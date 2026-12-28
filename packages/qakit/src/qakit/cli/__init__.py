"""The `qakit` command line (blueprint sections 5 and 14)."""

import argparse
import io
import sys
from collections.abc import Sequence
from pathlib import Path

from qakit.config import ConfigError
from qakit.config.doctor import CHECKS

from .config_show import value_lines


def main(argv: Sequence[str] | None = None) -> int:
    """Run one command and return its exit code: 0 for success, 1 for a problem in the setup."""
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="backslashreplace")  # a Windows pipe can't encode every character of a value
    args = _parser().parse_args(argv)
    return args.run(_find_project(Path.cwd()))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="qakit", description="Commands of the QA framework.")
    commands = parser.add_subparsers(required=True, metavar="command")

    doctor = commands.add_parser("doctor", help="check that this setup is ready to run tests")
    doctor.set_defaults(run=_doctor)

    config = commands.add_parser("config", help="look at the settings")
    config_commands = config.add_subparsers(required=True, metavar="command")
    show = config_commands.add_parser("show", help="print every setting with its source, secrets masked")
    show.set_defaults(run=_config_show)
    return parser


def _find_project(start: Path) -> Path:
    """The nearest folder upwards with config/base.toml, or `start`. A pyproject.toml is in each package too."""
    return next((folder for folder in (start, *start.parents) if (folder / "config/base.toml").is_file()), start)


def _doctor(project: Path) -> int:
    print(f"project: {project}")
    results = [check(project) for check in CHECKS]
    for name, passed, detail in results:
        print(f"{'ok' if passed else 'FAILED':<6}  {name}: {detail.replace('\n', '\n        ')}")
    return 0 if all(result.passed for result in results) else 1


def _config_show(project: Path) -> int:
    print(f"project: {project}")
    try:
        lines = value_lines(project)
    except ConfigError as error:
        print(error, file=sys.stderr)
        return 1
    print("\n".join(lines))
    return 0
