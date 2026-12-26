# Redis is down

**How it looks:** `/health/ready` says `"without": "redis"`. The app goes on, and this is what changes:

- Limits for requests are counted in each process. Each allows only its share, so nobody gets more than usual for long ([ADR 24](../adr/0024-shared-limits.md)).
- Chats go on only in the process that has them. Somebody may have to start a new one.
- Events wait in PostgreSQL. Totals are late but not wrong.

Set up [which copy you mean](README.md#first-say-which-copy-you-mean) first.

## Repair it

```bash
docker compose logs --tail 30 redis
docker compose up --no-deps --detach --wait redis
```

| What the log says | What to do |
| --- | --- |
| `Bad file format reading the append only file` | Its file is damaged. It has nothing that can't be made again, so start it empty: see below. |
| `OOM command not allowed` | It is full. Look at the [events](events-wait.md), as only a worker that stopped for long can fill it. |

To start it empty:

```bash
docker compose exec -T redis redis-cli FLUSHALL
flask accounts delete-again
```

The second command also puts the list of deleted accounts back into Redis. The relay notices missing events and sends them again.

## See that it worked

```bash
docker compose exec -T redis redis-cli PING
```
