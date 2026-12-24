# 2. Use Go to take in measurements and relay events

**Status:** Accepted, December 2026. To be checked against measurements at the end of Phase 1.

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
- We will compare it with saving the same events one at a time from Flask, and record the result here even if Go does not win.
