# The web app is slow or fails

Set up [which copy you mean](README.md#first-say-which-copy-you-mean) first.

## One request failed

Each answer has a header `X-Request-ID`, and each line in the log has the same ID. Put it in place of `REQUEST-ID`:

```bash demo
docker compose logs web | grep REQUEST-ID || true
```

The log says which route failed and how long it took. It never has what somebody typed.

## All of it is slow

```bash
docker stats --no-stream
```

- **The web app uses all of its processor time:** more people are there than one process can serve. Set `WEB_CONCURRENCY` higher and start it again. [Load tests](../load-tests.md) show how much each process adds.
- **PostgreSQL uses all of it:** see [the database](database-down.md).
- **Neither:** it waits for Google or the AI provider. Only searches are slow then.

## It fails since an update

Go back to the version before, and look for the reason later. For the demo:

```bash demo
docker compose up --no-deps --build --detach --wait web
```

Run it after `git switch --detach` to the older commit. An older version works with a newer database if the update only added tables or columns. If a page fails anyway, [restore the backup](restore.md) from before the update.

## See that it worked

```bash demo
docker compose exec -T web python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/health/ready').read())"
```
