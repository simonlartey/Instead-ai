# 7. Keep our own catalog, and measure distance with PostGIS

**Status:** Accepted, December 2026

## Problem
To say that something is missing in a town, the app has to know what is there: what is offered, at what price, when and where. A gap in our data must not look like a gap in the town.

## Decision
**Our own data only.** The catalog holds invented data now, and what owners enter later. Google's terms do not allow keeping its place details, so nothing from Google goes in. The database accepts only the sources `owner` and `simulator`.

**Real and invented stay apart.** A business has the same kind as its area, and its locations and offers have the same kind as the business. Foreign keys enforce this. A simulated offer can't be saved in a real area.

**"Not known" is an answer.** Every question gets yes, no or not known, with a reason:

| | Not known is saved as |
|---|---|
| Price | Empty. 0 means free. |
| Needs, such as Wi-Fi | In neither of two lists, "met" and "not met" |
| Availability | `unknown` |
| Hours | No row for that weekday. A closed day has a row without times. |
| Anything old | The date it was last confirmed is more than 90 days ago (`CATALOG_FRESH_DAYS`) |

Old information is neither yes nor no. Neither is a confirmation dated in the future, which would never get old. An empty catalog means that nothing is known.

**A location needs a point.** An owner who enters an address gets one. A business without a location can exist, but it can't have offers.

## Opening hours
- Hours are local times in the time zone of the area. An end that is not after the start is on the next day, and equal times mean 24 hours.
- An exception for a date replaces everything that **starts** on that date. The night before still runs to its end.
- "Open late on Friday" means Friday 10 PM to Saturday 6 AM. "Yes" needs at least one open hour, and the reason says whether it is open the whole time or part of it.
- Lengths are measured in real time. In the night of a clock change, the late night has 7 or 9 hours. A time that happens twice means the first one.
- If a day is not known, the answer can be "not known" for the day after it too, because that night could have been a long one.
- The database refuses hours that overlap on one day, and hours on a closed day.

## Distance: PostGIS or a formula
The haversine formula treats the Earth as a ball. PostGIS measures on its real shape and can use a spatial index. `python -m evaluation.distance` compares both on the same random points, with the median of 30 runs, in a container on a 2017 laptop. The code is the same each time, but the times will differ on another computer:

| Places | Within | Found | PostGIS | Formula |
|---|---|---|---|---|
| 60 | 1 km | 0 | 0.08 ms | 0.10 ms |
| 60 | 15 km | 22 | 0.69 ms | 0.60 ms |
| 5,000 | 1 km | 11 | 0.43 ms | 3.2 ms |
| 5,000 | 15 km | 2,181 | 58 ms | 54 ms |
| 100,000 | 1 km | 185 | 5.8 ms | 66 ms |
| 100,000 | 15 km | 44,244 | 1,320 ms | 1,046 ms |

- **The formula is accurate enough.** It differs by 0.12% on average and 0.28% at most, which is 55 m at 20 km. For 5,000 places and 15 km, it found 3 more.
- **The index is used at every size, but helps only when few places are close.** With many places and a short distance it is about 10 times faster. When about half of them match, it is no faster than reading them all.
- **For one town, the formula would have been enough.** It has tens or hundreds of businesses, and both take under a millisecond.

PostGIS is used anyway, because it is already in the database image, one function gives meters without our own math, and more towns need no change. This is a choice for simplicity, not for speed.

## The extension
The migration adds PostGIS if it is missing. That needs a database role that may add extensions.

- **The databases from `infra/`** have PostGIS installed, and their role may add it. Nothing else is needed.
- **A role that may not:** the migration stops, says what to do and changes nothing. An administrator runs `CREATE EXTENSION postgis` once, and the same command then works.
- Going back removes the catalog tables and leaves PostGIS, because something else may use it.
- PostGIS brings its own table, `spatial_ref_sys`. Alembic ignores it, so `db check` stays clean.

## Consequences
- Until owners enter data, the app can't say that something is missing in a real town. That is the honest answer.
- Information gets old, so owners must confirm it again.
- One price for each offer is the least that one person usually pays. It can't describe a whole menu.
