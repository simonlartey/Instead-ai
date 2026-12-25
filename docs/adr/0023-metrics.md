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
- **No session, user or database query** is needed to read the page, so it still answers when PostgreSQL has stopped.

## Why the client library?
The Go service writes its few counters by hand. Histograms and labels need correct buckets, escaping and locks between threads. `prometheus-client` does this, is small, and needs no other package.

## What is not covered
- **Nothing collects the numbers yet.** No Prometheus server or dashboard runs beside the app, because it would need memory and care that a single computer doesn't need. Any collector that knows the format can read the page.
- **The numbers belong to one process** and start at zero when it starts. Gunicorn runs one worker today. With more than one, each needs its own address, or the library's mode for several processes.
- **The time ends when the answer is ready,** not when the last byte has reached the browser. Time in the queue before a thread is free is not in it either; the load tests measure that from outside.
