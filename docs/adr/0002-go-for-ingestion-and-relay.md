# 2. Use Go to take in measurements and relay events

**Status:** Accepted, December 2026. Measured on 24 December 2026, see below.

## Problem
Events arrive as many small writes, and every saved event has to be delivered to workers. This needs limits on parallel work, batching, and a shutdown that loses nothing.

## Options
1. Do it all in Flask.
2. Send every event through a Go service.
3. Split by the kind of event.

## Decision
Option 3. Each kind of event has exactly one path:

| Event | Path |
| --- | --- |
| Something a person does, such as a request | Flask saves it and its event in one transaction |
| A measurement, such as a finished search, and simulator traffic | The Go service saves it, many at a time |
| Delivery of every saved event | The Go relay |

A person who is told "saved" must be able to rely on it, so their action can't depend on a second service. A measurement can be missed without harm, so search never waits long for it.

## Consequences
- If the Go service is down, search and requests still work. Missed measurements are counted.
- The project has a second language to build, test and maintain.

## What the code decided
- **"Accepted" means committed.** The service answers only after the transaction, so an accepted event can't be lost. Up to 100 events share one transaction, and an event waits up to 10 ms for others.
- **Limits.** At most 1,000 events wait. After that the answer is 503, and nothing piles up in memory.
- **Flask never waits.** A background thread in the web app sends the event, with a limit of one second and no second try. If 100 events already wait, or the service is slow or stopped, the event is missed and counted in the log.
- **Which searches count.** New searches with a location inside an area, from people who share. A search near a named place is left out, because it can be about another area. Refining a search is not a new one.
- **One contract.** A JSON Schema file with shared examples is tested in Python and in Go. Unknown fields are refused.
- **Alembic owns the tables.** The service has a database role that can't read accounts, consents or the codes in saved events, and can't change tables.

## Measured
100 events a second for 60 seconds, five times each, in turns. Both sides checked the secret and the contract, and saved the event and its outbox entry. Go used batches. Flask used one transaction for each event, with one process and eight threads, as the app runs today. PostgreSQL, Redis, the relay and the load generator shared two virtual processors on a 2017 laptop (Intel i5-7360U) that was also in normal use. Times count from when each event was due.

| | Go | Flask, one at a time |
| --- | --- | --- |
| Half of the answers within | 14.4 to 14.8 ms | 9.1 to 9.5 ms in four runs, 10 s in one |
| 95% within, each run | 18, 164, 17, 18, 17 ms | 10,861, 19, 155, 95, 128 ms |
| Errors in 30,000 events | 0 | 3,784 |
| Processor use, of one core | 14 to 16% | 63 to 72% |

- Both can meet the target of 250 ms at this rate. Go did in five of five runs, and Flask in four of five.
- Flask answers a single event faster, because Go waits up to 10 ms to fill a batch.
- 3,782 of the Flask errors come from one run, in which it fell behind and did not recover. It works close to the limit of its one process, so a short pause of the computer is probably enough. We did not prove the cause. One more run with two processes had no errors and 95% within 52 ms.
- In single runs of 20 seconds, Go saved every event at 300 and at 1,000 a second (95% within 17 and 49 ms). Flask with one process kept up with neither.

So Go is not needed for speed at the traffic this project has. It gives room to grow, steadier times, and it keeps this work away from the process that answers searches.
