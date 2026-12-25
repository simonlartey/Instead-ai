"""Compare the exact search for similar sentences with an index.

    python -m evaluation.vector_search vectors.json

The file holds a list of vectors of real sentences. They are repeated
with small random changes to get more of them. It needs DATABASE_URL,
works on temporary tables and rolls back, so nothing stays. The results
are in docs/adr/0009-sentence-vectors.md.
"""

import json
import os
import statistics
import sys
import time
from pathlib import Path
from random import Random

from sqlalchemy import Connection, create_engine, text


SIZES = (1_000, 5_000, 20_000, 100_000)
SEARCHES = 30
LIMIT = 10
# How much each number changes. The similarity to the real sentence is
# then about 0.8.
SPREAD = 0.04

SEARCH = text(
    "SELECT id FROM sentences "
    "ORDER BY vector <=> CAST(:vector AS vector) LIMIT :limit"
)


def main(path: Path) -> None:
    vectors = json.loads(path.read_text("utf-8"))
    engine = create_engine(os.environ["DATABASE_URL"])

    with engine.connect() as connection:
        for size in SIZES:
            compare(connection, vectors, size)
            connection.rollback()


def compare(
    connection: Connection, vectors: list[list[float]], size: int
) -> None:
    chance = Random(1)
    add_vectors(connection, vectors, size, chance)
    wanted = [_change(chance.choice(vectors), chance) for _ in range(SEARCHES)]

    exact, exact_ms = search(connection, wanted)
    print(f"{size:>7} sentences, exact {exact_ms:7.1f} ms")

    started = time.monotonic()
    connection.execute(
        text(
            "CREATE INDEX sentences_index ON sentences "
            "USING hnsw (vector vector_cosine_ops)"
        )
    )
    seconds = time.monotonic() - started
    megabytes = connection.execute(
        text("SELECT pg_relation_size('sentences_index') / 1e6")
    ).scalar_one()
    # Small tables would not use the index by themselves.
    connection.execute(text("SET LOCAL enable_seqscan = off"))
    found, index_ms = search(connection, wanted)
    same = sum(
        len(set(one) & set(other))
        for one, other in zip(exact, found, strict=True)
    )
    print(
        f"{'':>7}            index {index_ms:7.1f} ms, "
        f"{same / (SEARCHES * LIMIT):.0%} of the same sentences, "
        f"{megabytes:.0f} MB, made in {seconds:.0f} s"
    )


def add_vectors(
    connection: Connection,
    vectors: list[list[float]],
    size: int,
    chance: Random,
) -> None:
    connection.execute(
        text(
            "CREATE TEMP TABLE sentences "
            f"(id integer, vector vector({len(vectors[0])})) ON COMMIT DROP"
        )
    )

    for start in range(0, size, 1_000):
        connection.execute(
            text(
                "INSERT INTO sentences VALUES (:id, CAST(:vector AS vector))"
            ),
            [
                {
                    "id": number,
                    "vector": str(_change(chance.choice(vectors), chance)),
                }
                for number in range(start, start + 1_000)
            ],
        )

    connection.execute(text("ANALYZE sentences"))


def search(
    connection: Connection, wanted: list[list[float]]
) -> tuple[list[list[int]], float]:
    """Return what was found and the median time."""

    found, times = [], []

    for vector in wanted:
        started = time.perf_counter()
        rows = connection.execute(
            SEARCH, {"vector": str(vector), "limit": LIMIT}
        ).all()
        times.append((time.perf_counter() - started) * 1000)
        found.append([row.id for row in rows])

    return found, statistics.median(times)


def _change(vector: list[float], chance: Random) -> list[float]:
    # The search by angle does not need the length to be 1.
    return [round(value + chance.gauss(0, SPREAD), 5) for value in vector]


if __name__ == "__main__":
    main(Path(sys.argv[1]))
