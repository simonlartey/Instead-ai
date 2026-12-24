"""Commands for the invented towns. See docs/evaluation.md."""

import argparse
from pathlib import Path
from typing import Any

from simulation.files import DataError, make_files, read_world
from simulation.profiles import PROFILES
from simulation.similarity import closest_pairs


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m simulation",
        description="Invented towns with known answers.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    make = commands.add_parser("make", help="write two towns into a folder")
    make.add_argument("--profile", choices=PROFILES, default="tiny")
    make.add_argument("--seed", type=int, default=1)
    make.add_argument(
        "--folder",
        type=Path,
        help="simulation-data/<profile>-<seed> if not given",
    )

    load = commands.add_parser(
        "load", help="put the towns of a folder into the database"
    )
    load.add_argument("folder", type=Path)

    commands.add_parser(
        "remove", help="delete the towns from the database again"
    )

    similar = commands.add_parser(
        "similar", help="show the closest sentences of different splits"
    )
    similar.add_argument("--count", type=int, default=10)

    options = parser.parse_args(arguments)

    if options.command == "make":
        return _make(options)

    if options.command == "similar":
        for pair in closest_pairs(options.count):
            print(
                f"{pair.similarity:.2f}  {pair.first_split}: {pair.first}"
                f"\n      {pair.second_split}: {pair.second}"
            )

        return 0

    return _change_database(options)


def _make(options: argparse.Namespace) -> int:
    folder = options.folder or Path(
        "simulation-data", f"{options.profile}-{options.seed}"
    )
    manifest = make_files(options.profile, options.seed, folder)
    counts = ", ".join(
        f"{number:,} {name}" for name, number in manifest["counts"].items()
    )
    print(f"Made in {folder}: {counts}.")
    print(f"Checksum: {manifest['checksum']}")

    return 0


def _change_database(options: argparse.Namespace) -> int:
    # Only these commands need the app and its settings.
    from app import create_app
    from app.startup import StartupError
    from simulation.load import TownError, load_towns, remove_towns

    try:
        with create_app().app_context():
            if options.command == "remove":
                print("Removed: {}.".format(_describe(remove_towns())))
                return 0

            world, _ = read_world(options.folder / "world")
            result = load_towns(world)
    except (DataError, StartupError, TownError) as error:
        print(f"Error: {error}")
        return 1

    if result is None:
        print("The towns are there already. Nothing changed.")
    else:
        print(f"Loaded: {_describe(result)}.")
        print("The relay and the worker count the events now.")

    return 0


def _describe(result: Any) -> str:
    return ", ".join(
        f"{number:,} {name}" for name, number in result._asdict().items()
    )


if __name__ == "__main__":
    raise SystemExit(main())
