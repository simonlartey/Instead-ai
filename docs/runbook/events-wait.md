# Events wait

**How it looks:** `instead_work_waiting` rises for `stream` (not yet sent to Redis) or `totals` (sent, but not counted). Owners see old numbers. Nothing is lost.

Set up [which copy you mean](README.md#first-say-which-copy-you-mean) first.

## Repair it

`stream` waits for the relay, and `totals` for the worker. Look at both and start them:

```bash
docker compose logs --tail 20 events-relay worker
docker compose up --no-deps --detach --wait events-relay worker
```

If `instead_work_failed` for `totals` is above 0, some events were given up. See why:

```bash
docker compose exec -T postgres psql -U instead instead -c "SELECT reason, count(*), max(failed_at) AS newest FROM failed_events GROUP BY reason"
```

`unknown schema version` means that they come from a newer version of the app, so update the worker first. Then try all of them again:

```bash
flask demand replay
```

## If a total is wrong

This compares every total with a direct count. While events wait, some have to differ, so wait first.

```bash
flask demand check --fix
```

## See that it worked

This number has to go down to 0. The worker counts some tens of events in a second:

```bash
docker compose exec -T postgres psql -U instead instead -Atc "SELECT count(*) FROM event_outbox o LEFT JOIN processing_receipts USING (event_id) LEFT JOIN failed_events f USING (event_id) WHERE handled_at IS NULL AND f.event_id IS NULL"
```
