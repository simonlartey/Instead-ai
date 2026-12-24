"""Compare PostGIS with the haversine formula on the same points.

    python -m evaluation.distance

It needs DATABASE_URL and a database with the catalog tables. It works
on temporary copies and rolls back, so nothing stays. The results are in
docs/adr/0007-catalog.md.
"""

import os
import statistics

from sqlalchemy import Connection, create_engine, text


CENTER = {"latitude": 44.552, "longitude": -69.6317}
SIZES = (60, 5_000, 100_000)
RUNS = 30

# The Earth as a ball with its mean radius.
HAVERSINE = """
2 * 6371008.8 * asin(sqrt(
    power(sin(radians(latitude - :latitude) / 2), 2)
    + cos(radians(latitude)) * cos(radians(:latitude))
    * power(sin(radians(longitude - :longitude) / 2), 2)
))"""
HERE = "geography(ST_SetSRID(ST_MakePoint(:longitude, :latitude), 4326))"
QUERIES = {
    "PostGIS": (
        f"SELECT id FROM places WHERE ST_DWithin(point, {HERE}, :meters)"
    ),
    "haversine": f"SELECT id FROM places WHERE {HAVERSINE} <= :meters",
}


def main() -> None:
    engine = create_engine(os.environ["DATABASE_URL"])

    with engine.connect() as connection:
        for size in SIZES:
            _add_points(connection, size)

            if size == SIZES[-1]:
                _compare_distances(connection)

            for meters in (1_000, 15_000):
                _compare_speed(connection, size, meters)

            connection.rollback()


def _add_points(connection: Connection, size: int) -> None:
    connection.execute(
        text(
            "CREATE TEMP TABLE places "
            "(LIKE business_locations INCLUDING ALL) ON COMMIT DROP"
        )
    )
    # The same points each time, up to about 20 km from the center.
    connection.execute(text("SELECT setseed(0.42)"))
    connection.execute(
        text(
            "INSERT INTO places "
            "(id, business_id, is_synthetic, latitude, longitude) "
            "SELECT n, n, true, :latitude + (random() - 0.5) * 0.36, "
            ":longitude + (random() - 0.5) * 0.5 "
            "FROM generate_series(1, :size) n"
        ),
        {**CENTER, "size": size},
    )
    connection.execute(text("ANALYZE places"))


def _compare_distances(connection: Connection) -> None:
    worst_meters, worst_share, average_share = connection.execute(
        text(
            "SELECT max(abs(a - b)), max(abs(a - b) / a), "
            f"avg(abs(a - b) / a) FROM (SELECT ST_Distance(point, {HERE}) "
            f"AS a, {HAVERSINE} AS b FROM places) AS both_ways"
        ),
        CENTER,
    ).one()
    print(
        f"The formula differs by up to {worst_meters:.1f} m, or "
        f"{worst_share:.2%} (on average {average_share:.2%})."
    )


def _compare_speed(connection: Connection, size: int, meters: int) -> None:
    for name, query in QUERIES.items():
        times = []

        for _ in range(RUNS):
            plan = connection.execute(
                text(f"EXPLAIN (ANALYZE, FORMAT JSON) {query}"),
                {**CENTER, "meters": meters},
            ).scalar_one()[0]
            times.append(plan["Execution Time"])

        node = plan["Plan"]
        print(
            f"{size:>7} places, {meters:>6} m, {name:9} "
            f"{statistics.median(times):8.2f} ms, "
            f"{node['Actual Rows']:>6.0f} found, {_describe(node)}"
        )


def _describe(node: dict) -> str:
    index = node.get("Index Name") or next(
        (child.get("Index Name") for child in node.get("Plans", ())), None
    )

    return f"{node['Node Type']}{' with the index' if index else ''}"


if __name__ == "__main__":
    main()
