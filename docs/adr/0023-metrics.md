# 23. Numbers about the running app, without anything private

**Status:** Accepted, December 2026.

## Problem
The log has a line for each request, but no totals. Nobody can see that a page got slower, that more requests fail, or that all database connections are in use, without reading thousands of lines. The load tests of this phase need the same numbers.

## Decision
**The web app shows its numbers at `/metrics`,** in the text format of Prometheus, as the [events service](../../services/events/README.md) already does:

| Name | What it says |
|---|---|
| `instead_http_requests_total` | Answers by method, route and status |
| `instead_http_request_seconds` | Time until the answer was ready, by method and route |
| `instead_http_requests_open` | Requests that are being answered now |
| `instead_database_query_seconds` | Time of each database statement |
| `instead_database_connections_used` | Database connections in use now |

- **The route is the one in the code.** `/api/v1/businesses/<int:business_id>/offers`, never the number of a shop. An unknown address is `unknown`, and an unknown method is `other`, because both can hold anything somebody types. This also keeps the number of labels small.
- **Only with a token.** The totals show how many people use which part. Without `METRICS_TOKEN` the page does not exist, and a wrong token gets the same 404.
- **Not counted:** health checks and `/metrics` itself. They run every few seconds and would hide the requests of people.
- **No session or user** is needed, and the page still answers when PostgreSQL has stopped.

## The workers
**The web app also shows how much work waits,** because a worker that has stopped can't tell anybody:

| Name | What it says |
|---|---|
| `instead_work_waiting` | Pieces of work that wait |
| `instead_work_oldest_seconds` | How long the oldest one has waited |
| `instead_work_failed` | Pieces that were given up, until somebody tries again |
| `instead_daily_last_done_timestamp_seconds` | When a part of the [daily work](0026-daily-work.md) was last finished |

The label `work` is `stream` (events for the Go relay), `totals` (events for the worker), `messages` (jobs for the messenger) or `sentences` (invented sentences for the reader). The numbers are read from PostgreSQL when somebody asks. If that takes more than 2 seconds or fails, they are left out and not shown as 0, which would look good.

**Each Python worker counts its own work** at `/metrics` on port 8080 of its container: `instead_worker_jobs_total` by kind and result, `instead_worker_job_seconds`, `instead_worker_outages_total` and `instead_worker_last_success_timestamp_seconds`. The messenger and the reader do this only with `WORKER_METRICS_PORT`, which Compose sets. The ports are not open outside of the containers, so they need no token. The older `instead_worker_events_total` stays.

A stopped worker shows as a number that rises in the web app. A slow or failing one shows in its own times and results.

## Why the client library?
The Go service writes its few counters by hand. Histograms and labels need correct buckets, escaping and locks between threads. `prometheus-client` does this, is small, and needs no other package.

## What is not covered
- **Nothing collects the numbers yet.** No Prometheus server or dashboard runs beside the app, because it would need memory and care that a single computer doesn't need. Any collector that knows the format can read the page.
- **The numbers start at zero** when the app starts. With several processes, the page adds them up (`gunicorn.conf.py`).
- **The time ends when the answer is ready,** not when the last byte has reached the browser. Time in the queue before a thread is free is not in it either; the load tests measure that from outside.
