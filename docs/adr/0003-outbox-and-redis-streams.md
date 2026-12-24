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

The last three need receipts and workers, which come in the next part. Until then, `events resend` sends the events of a time range again.

Delivery is therefore at least once, and each event takes effect once. This is not a claim of exactly-once delivery.

## What the code decided
- **Claims.** A relay claims up to 100 waiting events with `FOR UPDATE SKIP LOCKED` and a lease of 30 seconds. Two relays never hold the same event at the same time. If one stops, the other takes over when the lease ends.
- **Retries.** After a failure the delay doubles, up to 30 seconds, and half of it is random. The relay looks at Redis before it claims, so an outage uses up no attempts. Nothing is given up while its event exists.
- **What is in the stream.** The event ID and the schema version. Everything else stays in PostgreSQL. When someone cancels or stops sharing, the event is deleted there, and an ID without an event is normal. **Readers must ignore it.**
- **A bounded stream.** Entries are removed when every group of readers has confirmed them, or after 30 days, when their events no longer exist. At 100,000 entries the relay stops, and events wait in PostgreSQL. Until there are readers, nothing is confirmed, so the stream can reach that limit.
- **Redis without memory.** Redis runs with `noeviction`, so it refuses new entries instead of dropping old ones. The events wait and are tried again.
- **Repairs.** `events resend` clears the sent mark for a time range. With receipts, the same step can choose events that were sent some minutes ago and have none.

The next part must create its group of readers from ID `0`, because a group that starts at the end would skip the events that are already there.

## Consequences
- We write and test the retry logic ourselves.
- Events may arrive late or out of order, so totals are calculated from the time an event happened.
