# Events service

One Go program that saves measurements and delivers events. [ADR 2](../../docs/adr/0002-go-for-ingestion-and-relay.md) explains why it exists, and [ADR 3](../../docs/adr/0003-outbox-and-redis-streams.md) how delivery works. The app runs without it: searches and requests still work, finished searches are not counted, and events wait in PostgreSQL.

| Command | What it does |
|---|---|
| `events serve` | Answers `POST /internal/events` and saves many events in one transaction |
| `events relay` | Sends the ID and schema version of each saved event to a Redis Stream |
| `events resend --from TIME [--to TIME]` | Makes events that were sent in a time range wait again, for when Redis lost its data |
| `events check` | Asks the health check of the running command, for containers |

The IDs in the stream are read by the [worker](#the-worker), which is part of the Python app.

## Run it for development

The normal start command does not start this service. After the steps in the [development guide](../../docs/development.md#set-up):

1. Give the service and the worker their own database roles. They can only do what their SQL needs, and they can't read who a person is.

   ```bash
   EVENTS_DATABASE_PASSWORD=local-only python -m flask --app run.py events set-up-role
   WORKER_DATABASE_PASSWORD=local-only python -m flask --app run.py demand set-up-role
   ```

2. Start them.

   ```bash
   docker compose -f infra/compose.yaml up --build --detach --wait events events-relay worker
   ```

3. Add these lines to `.env` and start the app again.

   ```env
   EVENTS_SERVICE_URL=http://127.0.0.1:58080
   EVENTS_SERVICE_SECRET=local-only-not-a-secret-0123456789
   ```

Look at the stream, and stop the service:

```bash
docker compose -f infra/compose.yaml exec redis redis-cli XLEN instead:events
docker compose -f infra/compose.yaml stop events events-relay worker
```

If Redis loses its data, the worker has the lost events sent again after about 5 minutes. You can also do it by hand for a period. Repeats do no harm:

```bash
docker compose -f infra/compose.yaml exec events-relay /events resend --from 2027-01-31T08:00:00Z
```

## The worker

`python -m app.demand.worker` reads the stream and turns events into totals. For each event it saves the totals and a receipt in one transaction, and only then confirms the ID to Redis.

| Command | What it does |
|---|---|
| `flask --app run.py demand check` | Compares every open total with a direct count of the events |
| `flask --app run.py demand check --fix` | Counts the ones that differ again |
| `flask --app run.py demand replay` | Sends the events on the failed list again, after their cause is fixed |

It needs `DATABASE_URL`, with the role from `demand set-up-role`, and `REDIS_URL`. These are optional:

| Variable | Default | Purpose |
|---|---|---|
| `EVENTS_STREAM` | `instead:events` | Name of the stream |
| `WORKER_RETRY_SECONDS` | `30` | How long an unconfirmed event waits before it is tried again |
| `WORKER_REPAIR_SECONDS` | `300` | An event sent this long ago without a receipt is sent again. Keep it above `EVENTS_LEASE_SECONDS`. |
| `WORKER_HEALTH_PORT` | `8080` | Where it answers the health check and `/metrics` |

Several workers can run at the same time.

## Settings of the Go service

| Variable | For | Default | Purpose |
|---|---|---|---|
| `EVENTS_DATABASE_URL` | All | None | PostgreSQL, with the role from `events set-up-role` |
| `EVENTS_SERVICE_SECRET` | `serve` | None | Shared with Flask. At least 32 random characters. |
| `EVENTS_REDIS_URL` | `relay` | None | Redis |
| `EVENTS_ADDRESS` | Both | `:8080` | Where to answer |
| `EVENTS_QUEUE_SIZE` | `serve` | `1000` | Events that may wait for the database |
| `EVENTS_STREAM` | `relay` | `instead:events` | Name of the stream |
| `EVENTS_STREAM_LIMIT` | `relay` | `100000` | At this length the relay stops, and events wait in PostgreSQL |
| `EVENTS_LEASE_SECONDS` | `relay` | `30` | How long a claim lasts before another relay may take over |

## POST /internal/events

The body is one event that fits [demand-event.schema.json](contract/demand-event.schema.json). Python and Go test the same [examples](contract/examples.json), so the two can't drift apart. The app may send only `search_completed`, because Flask saves what a person does. The simulator may send any type, but only to invented areas.

| Status | Meaning |
|---|---|
| 201 `accepted` | The event is committed |
| 200 `duplicate` | It was saved before |
| 200 `ignored` | The person no longer shares, so nothing is saved |
| 401, 413, 415, 422 | Wrong secret, more than 4 KiB, not JSON, or not a valid event. Sending it again does not help. |
| 503 | Too many events wait, or the database did not answer. Sending it again is safe. |

## Health, counters and logs

Both Go commands and the worker answer `GET /health/live`, `GET /health/ready` and `GET /metrics`. The worker counts events handled, repeated, gone, tried again and failed, and shows times and outages like the other Python workers ([ADR 23](../../docs/adr/0023-metrics.md)). The Go counters show events accepted, refused, ignored and turned away, and for the relay events sent, retried and waiting, with the age of the oldest. Logs are JSON with the request ID from Flask. They never hold anything from an event.

## Tests

You need Go 1.26 and a PostgreSQL and Redis that the tests may empty. The database name must contain `test`:

```bash
export EVENTS_TEST_OWNER_URL=postgresql://instead:local-only@127.0.0.1:55432/instead_test
export EVENTS_TEST_DATABASE_URL=postgresql://instead_events:local-only@127.0.0.1:55432/instead_test
export EVENTS_TEST_REDIS_URL=redis://127.0.0.1:56379/1
DATABASE_URL=$EVENTS_TEST_OWNER_URL python -m flask --app run.py db upgrade
DATABASE_URL=$EVENTS_TEST_OWNER_URL EVENTS_DATABASE_PASSWORD=local-only python -m flask --app run.py events set-up-role
cd services/events
go test -race -p 1 ./...
```

Without these variables, only the tests that need no database run. The Python tests drop the tables of `instead_test`, so run the two `flask` commands again after them.

`loadtest` has the load generator, and the Flask version that ADR 2 compares with.
