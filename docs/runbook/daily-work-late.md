# The daily work is late

**How it looks:** `instead_daily_last_done_timestamp_seconds` is older than two days for `clean_up` or `opportunities`. Old data may stay too long, and the needs that owners see are old.

Set up [which copy you mean](README.md#first-say-which-copy-you-mean) first.

## Repair it

```bash
docker compose logs --tail 20 daily
docker compose exec -T postgres psql -U instead instead -c "SELECT * FROM daily_runs"
docker compose up --no-deps --detach --wait daily
```

It makes up for missed days as soon as it runs. If a part fails again and again, the log has the name of the error. This does the second part by hand and shows all of the error:

```bash
flask daily
```

## See that it worked

The table `daily_runs` has the date of today for both parts. Before 3 in the morning it is the date of yesterday.
