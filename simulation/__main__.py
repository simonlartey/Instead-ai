"""Commands for the invented towns. See docs/evaluation.md."""

import argparse
from pathlib import Path

from simulation.files import make_files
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

    similar = commands.add_parser(
        "similar", help="show the closest sentences of different splits"
    )
    similar.add_argument("--count", type=int, default=10)

    options = parser.parse_args(arguments)

    if options.command == "make":
        return _make(options)

    for pair in closest_pairs(options.count):
        print(
            f"{pair.similarity:.2f}  {pair.first_split}: {pair.first}"
            f"\n      {pair.second_split}: {pair.second}"
        )

    return 0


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


if __name__ == "__main__":
    raise SystemExit(main())
