# Messages wait

**How it looks:** `instead_work_waiting` for `messages` rises, or a new offer is published and nobody hears about it.

Set up [which copy you mean](README.md#first-say-which-copy-you-mean) first.

## Repair it

```bash
docker compose logs --tail 20 messenger
docker compose up --no-deps --detach --wait messenger
```

If `instead_work_failed` for `messages` is above 0, jobs were given up after some tries. See why, and try them again:

```bash
docker compose exec -T postgres psql -U instead instead -c "SELECT kind, reason, count(*) FROM message_jobs WHERE failed_at IS NOT NULL GROUP BY kind, reason"
flask messages retry
```

Doing a job twice is safe. The database allows each person one message of each kind about an offer.

## See that it worked

```bash
docker compose exec -T postgres psql -U instead instead -Atc "SELECT count(*) FROM message_jobs WHERE done_at IS NULL AND failed_at IS NULL"
```

It has to be 0 after a few seconds. Somebody who still has no message may have turned messages off, or their request has ended.
