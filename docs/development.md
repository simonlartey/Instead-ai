# Development

How to run Instead on your own computer and change it. To only try it, use the [demo](../README.md#getting-started).

## Set up

You need Python 3.11, Docker with Compose, and Node.js only for JavaScript syntax checks. PostgreSQL and Redis run in containers, and Flask runs on your computer.

1. Create a virtual environment and install the dependencies. On Windows, activate it with `.venv\Scripts\Activate.ps1`.

   ```bash
   python -m venv .venv
   source .venv/bin/activate
   python -m pip install -r requirements.txt
   ```

2. Create the environment file. It works as it is. Add keys only for the live providers.

   ```bash
   cp .env.example .env
   ```

3. Start PostgreSQL and Redis.

   ```bash
   docker compose -f infra/compose.yaml up --build --detach --wait
   ```

4. Create the tables and the invented people.

   ```bash
   python -m flask --app run.py db upgrade
   python -m flask --app run.py demo seed
   ```

5. Start the app, then open http://127.0.0.1:5000.

   ```bash
   python run.py
   ```

`docker compose -f infra/compose.yaml stop` stops PostgreSQL and Redis and keeps their data.

The business portal at `/business` has to be built once, with Node 24. See [portal/README.md](../portal/README.md).

The [events service](../services/events/README.md) and its worker are optional. Without them, finished searches are not counted and demand events wait in PostgreSQL.

## Running the app

### Development server

```bash
python run.py
```

### With gunicorn, as on a server

```bash
gunicorn run:app
```

### Health and logs

- `GET /health/live` answers when the process runs.
- `GET /health/ready` answers 200 when the database can be used, and 503 otherwise. If Redis has stopped, the app goes on and the answer says `"without": "redis"`.
- `GET /metrics` shows requests, times, database use and the work that waits for the workers, for Prometheus, to whoever sends `Authorization: Bearer <METRICS_TOKEN>`. Without that setting it answers 404. [ADR 23](adr/0023-metrics.md) lists the numbers.

`python3 -m loadtest` measures the app with 20, 50 and 100 people at once ([docs/load-tests.md](load-tests.md)).

Logs are JSON, one line for each request, with the method, route, status, duration and request id. The id is also in the `X-Request-ID` response header. Logs leave out search text, email addresses, full URLs and the messages of exceptions.

### Security headers

Each answer tells the browser to load code only from Instead, and the dashboard also allows Google's map and photos. So don't write scripts, styles or `onclick` into a template. A request can have up to 64 KB. See [ADR 28](adr/0028-security-headers.md).

### Provider modes

Use deterministic providers during development and automated tests:

```env
PLACES_PROVIDER=mock
ASSISTANT_PROVIDER=fake
```

Use live providers only after configuring the required credentials:

```env
PLACES_PROVIDER=google
ASSISTANT_PROVIDER=openai
```

## Configuration

Configuration is loaded from environment variables through `config.py`. Never commit a populated `.env` file.

| Variable | Required | Default | Purpose |
|---|---:|---|---|
| `APP_ENV` | No | None | `development`, `test`, `demo` or `production`. The app does not start with any other value. |
| `FLASK_ENV` | No | None | `production` has the same effect as `APP_ENV=production`. The `Procfile` sets it. |
| `SECRET_KEY` | Production and demo | Development fallback | Signs Flask session data. Use a strong random value in production, where the app does not start without one. |
| `DEMAND_CODE_KEY` | Production and demo | Development fallback | Makes the codes that stand for people in demand events. Use a strong random value that differs from `SECRET_KEY`. If it changes, events saved earlier can't be found when someone stops sharing, and stay until they are 30 days old. |
| `DATABASE_URL` | Yes | None | PostgreSQL connection string. The app does not start without one. |
| `REDIS_URL` | No | None | Redis connection string. Needed for more than one process. Holds the counts of the request limits ([ADR 24](adr/0024-shared-limits.md)) and the open chats ([ADR 25](adr/0025-shared-chats.md)). Without it, both are in memory. |
| `WEB_CONCURRENCY` | No | `1` | How many processes gunicorn starts. The app reads it too, to share the limits fairly when Redis stops. |
| `EVENTS_SERVICE_URL` | No | None | Address of the [events service](../services/events/README.md). Without it, finished searches are not counted. |
| `EVENTS_SERVICE_SECRET` | With `EVENTS_SERVICE_URL` | None | Shared with that service. At least 32 random characters that differ from the other keys. |
| `METRICS_TOKEN` | No | None | At least 32 random characters. Whoever sends it can read `/metrics`. Without it, that page does not exist. |
| `DEMO_SIGN_IN` | No | Off | `1` lets anyone sign in as an invented person. Works only when `APP_ENV` is `development` or `demo`. |
| `DEMO_OVER_HTTP` | No | Off | `1` lets the demo keep its session cookie over plain HTTP, for a demo on your own computer. |
| `GOOGLE_OAUTH_CLIENT_ID` | For Google login | None | Google OAuth client ID. |
| `GOOGLE_OAUTH_CLIENT_SECRET` | For Google login | None | Google OAuth client secret. |
| `PLACES_PROVIDER` | No | `mock` | Places implementation. Supported values: `mock`, `google`. |
| `PLACES_API_KEY` | For live Places | None | Google Places API key. |
| `PLACES_REQUEST_TIMEOUT_SECONDS` | No | `10` | Timeout for Places requests. |
| `MAPS_JAVASCRIPT_API_KEY` | For live maps | None | Google Maps JavaScript API key exposed to the dashboard through server configuration. |
| `GOOGLE_MAP_ID` | Optional | None | Google Map ID for map styling or advanced markers. |
| `ASSISTANT_PROVIDER` | No | `fake` | Assistant implementation. Supported values: `fake`, `openai`. |
| `OPENAI_API_KEY` | For OpenAI mode | None | OpenAI API credential. |
| `ASSISTANT_MODEL` | For OpenAI mode | None | OpenAI model used by assistant providers. |
| `SEARCH_RATE_LIMIT` | No | `10 per minute;100 per day` | Searches and follow-ups allowed per user. |
| `DISCOVERY_RATE_LIMIT` | No | `30 per hour` | Discovery collections each user may load. One collection makes 1 to 3 Google searches. |
| `DISCOVERY_PHOTO_RATE_LIMIT` | No | `20 per hour` | Times each user may load the photos on the four Discover cards. Each time makes 4 Google searches. Past the limit, the cards show icons only. |
| `PHOTO_RATE_LIMIT` | No | `300 per hour` | Place-photo requests allowed per user. |
| `SAVED_PLACES_RATE_LIMIT` | No | `30 per hour` | Requests for the names and addresses of saved places allowed per user. Each request looks up at most 25 places with Google. |
| `SAVED_PLACES_LIVE_RATE_LIMIT` | No | `90 per hour` | Requests for the ratings and hours of saved places allowed per user. Each request looks up at most 25 places with Google, at a higher price. |
| `USAGE_VIEWER_EMAILS` | For the usage dashboard | None | Comma-separated accounts that may open `/admin/usage` and `/admin/demand`. Their own activity is not counted. |
| `CATALOG_FRESH_DAYS` | No | `90` | Catalog information that was confirmed longer ago counts as not known. |
| `USAGE_TIME_ZONE` | No | `America/New_York` | Time zone for daily and weekly counts. |
| `ADMIN_EMAILS` | For moderation access | None | Comma-separated list of authorized administrator email addresses when supported by the active configuration. |
| `OAUTHLIB_INSECURE_TRANSPORT` | Local OAuth only | Disabled | Allows OAuth over local HTTP. Never enable in production. |

`.env.example` has a complete local configuration.

### Environments

| Environment | Google and OpenAI | Demo sign-in | Database |
|---|---|---|---|
| `development` | Optional | If turned on | Not marked as a demo |
| `test` | Never used by the tests | Never | Not marked as a demo |
| `demo` | The app does not start with keys present | If turned on | Marked as a demo |
| `production` | Optional | Never | Not marked as a demo |

`python -m flask --app run.py demo mark` marks an empty database as a demo. The mark can't be changed or removed, and a server refuses to start when its environment and database don't match. [ADR 6](adr/0006-isolated-demo.md) explains why.

For live AI and place retrieval:

```env
PLACES_PROVIDER=google
PLACES_API_KEY=your-google-places-key
MAPS_JAVASCRIPT_API_KEY=your-google-maps-key

ASSISTANT_PROVIDER=openai
OPENAI_API_KEY=your-openai-key
ASSISTANT_MODEL=your-configured-model
```

## Database migrations

Create a migration after changing SQLAlchemy models:

```bash
python -m flask --app run.py db migrate -m "describe the schema change"
```

Review the generated migration before applying it.

Apply all pending migrations:

```bash
python -m flask --app run.py db upgrade
```

Show the current migration revision:

```bash
python -m flask --app run.py db current
```

View migration history:

```bash
python -m flask --app run.py db history
```

Do not edit a migration that has already been applied in a shared or production environment. Create a new corrective migration instead.

## Invented towns

`simulation/` makes two invented towns with businesses, people and demand, and a separate answer key. They test the parts that find gaps between demand and supply. [docs/evaluation.md](evaluation.md) explains what they can and can't show.

```bash
python -m simulation make --profile demo
python -m simulation load simulation-data/demo-1
python -m simulation remove
```

- `make` only writes files. The profiles are `tiny` (456 events), `demo` (13,000) and `bench` (104,049), and `--seed` gives another town.
- `load` adds the towns to a development, test or demo database, never to a real area. Repeating it changes nothing.
- `remove` deletes both towns and everything in them, and nothing else. Do this before you load another profile.

Nothing is loaded by itself.

`app/needs/` reads what an invented sentence asks for. `python -m evaluation.reading` scores it, a separate container saves it together with the meaning as a vector ([ADR 9](adr/0009-sentence-vectors.md)), and the web app does not use it yet. `flask needs group` then puts similar sentences into groups ([ADR 10](adr/0010-groups.md)).

`flask daily` does the work of one day: it groups new sentences, decides what is missing ([ADR 8](adr/0008-gaps.md)) and ranks it ([ADR 11](adr/0011-opportunities.md)). It can run again at any time. The daily worker runs it each night, after deleting what is too old ([ADR 26](adr/0026-daily-work.md)):

```bash
docker compose -f infra/compose.yaml up --build --detach --wait daily
```

`flask demand trends` shows how demand changes from week to week.

## Move from an earlier SQLite version

Earlier versions kept their data in an SQLite file, which the first ones called `cityguide.db`. These steps call it `old.db`. Copy it once into the new, empty database:

1. Stop the app, then make a backup of the file.

   ```bash
   cp old.db old-backup.db
   ```

2. Add the `DATABASE_URL` line of `.env.example` to your `.env`. Keep your `SECRET_KEY`, so that you stay signed in.

3. Start PostgreSQL and Redis, and create the tables. Do not add the invented people first, because the copy needs an empty database.

   ```bash
   source .venv/bin/activate
   python -m pip install -r requirements.txt
   docker compose -f infra/compose.yaml up --build --detach --wait
   python -m flask --app run.py db upgrade
   ```

4. Copy the data, then start the app.

   ```bash
   python -m flask --app run.py import-sqlite old.db
   python run.py
   ```

The command prints only the number of rows in each table. It copies everything or nothing, and refuses a database that already has data, a demo and production. Only this command reads an SQLite file, and nothing changes or deletes it.
