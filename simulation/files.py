"""Writes the towns and the answers, and reads the towns again.

The answers go into a folder of their own, and nothing here reads them.
Only evaluation/answers.py does.
"""

import hashlib
import json
from pathlib import Path

from simulation.generate import World, generate
from simulation.profiles import VERSION


TOWNS = "towns.jsonl"
ARRIVALS = "arrivals.jsonl"
PHRASES = "phrases.jsonl"
MANIFEST = "manifest.json"


def make_files(profile: str, seed: int, folder: Path) -> dict:
    """Write one set of towns with its answers, and return the manifest."""

    world, answers = generate(profile, seed)
    made_from = {"version": VERSION, "profile": profile, "seed": seed}
    manifest = _write(
        folder / "world",
        {
            TOWNS: world.towns,
            ARRIVALS: world.arrivals,
            PHRASES: world.phrases,
        },
        {**made_from, "is_invented": True, "counts": count(world)},
    )
    _write(
        folder / "answers",
        {
            "cases.jsonl": answers.cases,
            "events.jsonl": answers.events,
            "notes.jsonl": [answers.notes],
        },
        {**made_from, "world": manifest["checksum"]},
    )

    return manifest


def count(world: World) -> dict[str, int]:
    events = {
        item["event"]["id"]: item["event"]
        for item in world.arrivals
        if "event" in item
    }

    return {
        "towns": len(world.towns),
        "businesses": sum(len(town["businesses"]) for town in world.towns),
        "people": len({event["person_code"] for event in events.values()}),
        "events": len(events),
        "arrivals": len(world.arrivals),
        "phrases": len(world.phrases),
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
