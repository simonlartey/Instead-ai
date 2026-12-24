"""Commands for the invented towns. See docs/evaluation.md."""

import argparse
from pathlib import Path

from simulation.files import make_files
from simulation.profiles import PROFILES


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m simulation",
        description="Invented towns to test and show the system.",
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

    options = parser.parse_args(arguments)

    return _make(options)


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
