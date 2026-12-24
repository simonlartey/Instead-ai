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

Delivery is therefore at least once, and each event takes effect once. This is not a claim of exactly-once delivery.

## Consequences
- We write and test the retry logic ourselves.
- Events may arrive late or out of order, so totals are calculated from the time an event happened.
