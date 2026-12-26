# When something is wrong

Start here. Each page is about one problem: how it looks, how to repair it, and how to see that it worked. `python3 infra/check_runbook.py` runs every command of these pages against a separate copy with invented data, so they are known to work.

## First, say which copy you mean

Run one of these in the main folder. All other commands use it.

The demo, where everything runs in containers:

```bash demo
export COMPOSE_FILE=infra/compose.demo.yaml
flask() { docker compose exec -T web flask --app run.py "$@"; }
```

Your own copy, where the web app runs outside:

```bash own
source .venv/bin/activate
export COMPOSE_FILE=infra/compose.yaml
flask() { python -m flask --app run.py "$@"; }
```

**Never run `docker compose down --volumes` for your own copy.** It deletes the database. No page here needs it.

## Then look

```bash
docker compose ps --all
docker compose logs --tail 20 postgres
```

- `/health/ready` of the web app says if it can work. `"without": "redis"` means that it works, but Redis is gone.
- `/metrics` says what waits and what was given up ([ADR 23](../adr/0023-metrics.md)).

| What you see | Page |
| --- | --- |
| The app answers 503, or `/health/ready` says `not ready` | [The database is down](database-down.md) |
| Data is missing or broken, or the disk is lost | [Restore a backup](restore.md) |
| `"without": "redis"` | [Redis is down](redis-down.md) |
| `instead_work_waiting` for `stream` or `totals` rises, or totals look wrong | [Events wait](events-wait.md) |
| `instead_work_waiting` for `messages` rises, or people hear nothing about offers | [Messages wait](messages-wait.md) |
| `instead_daily_last_done_timestamp_seconds` is older than two days | [The daily work is late](daily-work-late.md) |
| Pages are slow or show an error | [The web app is slow or fails](web-app-fails.md) |
| A key or password was seen by somebody | [A secret leaked](secret-leaked.md) |

Without any problem: [make a backup](backup.md), at least once a week and before each update of the database.
