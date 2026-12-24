"""Writes the towns into files, with a manifest."""

import hashlib
import json
from pathlib import Path

from simulation.generate import World, generate
from simulation.profiles import VERSION


TOWNS = "towns.jsonl"
ARRIVALS = "arrivals.jsonl"
MANIFEST = "manifest.json"


def make_files(profile: str, seed: int, folder: Path) -> dict:
    """Write one set of towns, and return the manifest."""

    world = generate(profile, seed)

    return _write(
        folder,
        {TOWNS: world.towns, ARRIVALS: world.arrivals},
        {
            "version": VERSION,
            "profile": profile,
            "seed": seed,
            "is_invented": True,
            "counts": count(world),
        },
    )


def count(world: World) -> dict[str, int]:
    events = [item["event"] for item in world.arrivals]

    return {
        "towns": len(world.towns),
        "businesses": sum(len(town["businesses"]) for town in world.towns),
        "people": len({event["person_code"] for event in events}),
        "events": len(events),
    }


def _write(folder: Path, files: dict[str, list], about: dict) -> dict:
    folder.mkdir(parents=True, exist_ok=True)
    checksums = {}

    for name, rows in files.items():
        content = "".join(
            json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n"
            for row in rows
        ).encode()
        (folder / name).write_bytes(content)
        checksums[name] = hashlib.sha256(content).hexdigest()

    manifest = {
        **about,
        "files": checksums,
        "checksum": _checksum(checksums),
    }
    (folder / MANIFEST).write_text(
        json.dumps(manifest, indent=2) + "\n", "utf-8"
    )

    return manifest


def _checksum(files: dict[str, str]) -> str:
    return hashlib.sha256(
        json.dumps(files, sort_keys=True).encode()
    ).hexdigest()
