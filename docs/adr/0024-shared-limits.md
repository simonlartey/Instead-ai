# 24. One request limit for all processes, also without Redis

**Status:** Accepted, December 2026.

## Problem
The limits (10 searches a minute, 30 codes at the counter a minute and so on) were counted in the memory of the process. So the app had to run as one process, and a restart gave everybody a new start. The load test shows that this one process is what gets full first ([load tests](../load-tests.md)).

## Decision
**Count in Redis,** in the same fixed windows as before. The limits themselves did not change.

**When Redis stops, the app goes on, and stricter.** Each process counts alone and allows its share: with a limit of 10 and 3 processes, 3 each. This is true for every limit. The ones that protect something (sign-in, codes, adding people to a team) need no list of their own that somebody could forget to update.

- **What was used before counts.** Each process remembers its own requests and what Redis said last.
- **What was used in between counts later.** When Redis is back, a process first tells it what it missed.
- **A wiped Redis does not start again** for a process that remembers more.
- **Nobody waits.** Redis has 0.25 seconds to answer. After a failure it is left alone for 5 seconds.
- **It is seen.** The log has a line, `/metrics` counts `instead_rate_limit_outages_total`, and `/health/ready` says `"without": "redis"`.

**No names in Redis.** The key would hold the account or the IP address. It is replaced by a code made with `SECRET_KEY`.

## Alternatives
- **Refuse everything without Redis.** Safest for the limits, but then Redis stops the whole app.
- **Allow everything without Redis.** Common, but whoever can stop Redis could then try codes as fast as they like.
- **The fallback of Flask-Limiter.** Each process would allow the whole limit, so 3 processes would allow three times as much, and it forgets what was used.
- **PostgreSQL.** One more write for every request, on the part that everything else needs.

## What is not covered
- **In the window in which Redis stops,** a process that never saw a person allows them its share, although they may have used all of the limit elsewhere. So up to 16 instead of 10 with 3 processes, once. After this window it is never more than the limit.
- **More than one computer.** The app knows only the processes of its own gunicorn. With several, `WEB_CONCURRENCY` would have to be the number of all of them.
- **A restart while Redis is stopped** forgets the counts of that process.

## How do we know?
Tests let several counters share a real Redis: 16 threads for one person get exactly 10, with Redis stopped 3 processes allow 9, and what was used before, during and after an outage is added up. A paused Redis delays one request and not the next ones. Another test signs in 12 times with the app and a stopped Redis.
