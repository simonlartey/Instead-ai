# The database is down

**How it looks:** pages answer 503 or 500, and `/health/ready` says `not ready`. The workers write `waits and tries again` in their logs.

Set up [which copy you mean](README.md#first-say-which-copy-you-mean) first.

## Repair it

Look why it stopped, and start it:

```bash
docker compose ps --all postgres
docker compose logs --tail 30 postgres
docker compose up --no-deps --detach --wait postgres
```

Nothing else has to be started again. The app and the workers connect by themselves. The longest wait between two tries is 30 seconds.

| What the log says | What to do |
| --- | --- |
| `No space left on device` | Make room on the computer. Never delete files of the database by hand. With Docker, `docker system df` shows what is large and `docker image prune` deletes only images that nothing uses. |
| `too many clients already` | Start the web app again. If it comes back, `WEB_CONCURRENCY` is too high for the database. |
| `invalid page` or `could not read block` | The disk is damaged. [Restore a backup](restore.md). |

If it runs but is slow, this shows what it does now, without the values of the queries:

```bash
docker compose exec -T postgres psql -U instead instead -c "SELECT pid, state, wait_event_type, now() - xact_start AS since, left(regexp_replace(query, '''[^'']*''', '?', 'g'), 60) AS query FROM pg_stat_activity WHERE datname = 'instead' AND state <> 'idle' ORDER BY since DESC NULLS LAST"
```

`SELECT pg_cancel_backend(pid)` stops one of them. Whoever asked gets an error, and nothing is half saved.

## See that it worked

```bash
docker compose exec -T postgres psql -U instead instead -c "SELECT count(*) AS accounts FROM users"
flask demand check
```

## Why nothing is lost

Whoever was told "yes" has it saved, because the app answers after the commit. `python3 infra/crash_offers.py` kills PostgreSQL in the middle of claims and checks this.
