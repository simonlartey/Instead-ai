# 26. A worker for the work of each day

**Status:** Accepted, December 2026.

## Problem
Two things have to happen each day. Old data has to be deleted, which we promise on the privacy page. And the needs of each area have to be compared with the offers again (`flask daily`). The first ran only when somebody opened the web app. The second ran only when somebody typed the command.

## Decision
**One small container, `python -m app.daily_worker`,** looks each minute whether the work of the day is done. The day starts at 3 in the morning in `USAGE_TIME_ZONE`.

1. **Clean-up** of usage counts, search texts, requests, interest, claims, messages, events and totals, each after its own time.
2. **Opportunities:** group sentences, decide about gaps, rank them.

- **Once for each day, also with two copies.** The table `daily_runs` has the last finished day of each part. Whoever takes the lock in PostgreSQL does what is missing, and the other one looks again later. The lock ends with its connection, so a killed worker does not keep it.
- **A missed day is made up for.** The worker asks what is done and not what time it is. If the computer was off for three days, the work starts right after the start. Clean-up then deletes everything that got too old in the meantime. Decisions are made for the last finished day, and not again for each day that was missed.
- **One part does not stop the other.** If ranking fails, old data is deleted anyway. What failed is tried again after 1, 2, 4 and up to 30 minutes.
- **Redis writes its file anew** afterwards, so that chats and counts that ended are gone from the disk too.

The web app still deletes old data on the first request of a day. So the promise also holds for somebody who runs only the web app.

## Alternatives
- **cron.** It is not in the container, starts nothing after a missed time and does not know about a second copy.
- **A task queue such as Celery.** A lot to run for two pieces of work a day.

## What is not covered
- The worker signs in to the database as the app, because deleting needs rights on many tables.
- PostgreSQL overwrites deleted rows on its disk only after a while, and a backup keeps what it had. [The runbook](../runbook/restore.md) says how a restore deletes it again.
