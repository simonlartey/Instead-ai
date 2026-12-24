# 3. PostgreSQL holds the truth, and Redis Streams delivers

**Status:** Accepted, December 2026

## Problem
Saving to the database and then sending to a queue can fail between the two steps. The event is then lost, or sent for something that was never saved.

## Options
1. Send to the queue directly.
2. Celery with Redis.
3. An outbox table in PostgreSQL, with Redis Streams for delivery.
4. Kafka.

## Decision
Option 3. An event is saved in the same transaction as the change it describes. The relay then sends its id to a stream. Celery's message format is built for Python, and here Go sends while Python receives. Kafka suits far more traffic and more teams than this project has.

## How failures are handled
- **The relay stops after sending, before marking it sent:** the event is sent again.
- **A worker stops after saving, before confirming:** the event arrives again. The worker saved a receipt in the same transaction as its result, so the repeat has no effect.
- **Redis loses its data:** events with no receipt are found in PostgreSQL and sent again.
- **An event can never be processed:** after a set number of tries it moves to a failed list and stops blocking others.

`python3 infra/crash_demo.py` makes all four happen and then compares the totals with a direct count.

Delivery is therefore at least once, and each event takes effect once. This is not a claim of exactly-once delivery.

## What the code decided
- **Claims.** A relay claims up to 100 waiting events with `FOR UPDATE SKIP LOCKED` and a lease of 30 seconds. Two relays never hold the same event at the same time. If one stops, the other takes over when the lease ends.
- **Retries.** After a failure the delay doubles, up to 30 seconds, and half of it is random. The relay looks at Redis before it claims, so an outage uses up no attempts. Nothing is given up while its event exists.
- **What is in the stream.** The event ID and the schema version. Everything else stays in PostgreSQL. When someone cancels or stops sharing, the event is deleted there, and an ID without an event is normal. **Readers must ignore it.**
- **A bounded stream.** Entries are removed when every group of readers has confirmed them, or after 30 days, when their events no longer exist. At 100,000 entries the relay stops, and events wait in PostgreSQL.
- **Redis without memory.** Redis runs with `noeviction`, so it refuses new entries instead of dropping old ones. The events wait and are tried again.
- **The worker** is Python, in its own process, because it shares the tables and rules of the app. Its group of readers starts at ID `0`, so it also gets what was there before it. It confirms an ID only after the commit.
- **Receipts.** The receipt is written first in the transaction. Two workers with the same event can't both write it, and the event can't be deleted until the transaction ends.
- **Totals are counted again, not raised by one.** For each event the worker takes a lock on the area and day, counts the different people in that cell from the events, and saves the number. The next one waits for the lock and then sees what the first one saved, so no update is lost and the order does not matter. Cancelling and stopping do the same. Everyone locks events first and days second, so they don't wait for each other forever.
- **The price of that:** work on one area and day happens one at a time, and each event costs one count. That is fine at the size of a town. For much more, one count could serve a whole batch.
- **Tries.** An event that fails is tried 5 times, about 30 seconds apart, while others go on. An outage of PostgreSQL or Redis is not the event's fault and uses up no tries of this kind. An event that is delivered 20 times without any answer is given up too, because it may be what stops the worker.
- **The failed list** holds the event ID and a safe reason: the type of the error, never its text. `demand replay` sends these events again.
- **Repairs happen on their own.** When the worker has nothing to read, it sends events again that were sent over 5 minutes ago and have no receipt. `events resend` does it by hand for a time range.

## Consequences
- We write and test the retry logic ourselves.
- Events may arrive late or out of order, so totals are calculated from the time an event happened, in the time zone of its area.
- If no worker runs for a while, nothing is lost, but the totals are old. `/admin/demand` shows how long the oldest event has waited.
