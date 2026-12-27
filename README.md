# Instead

![CI](https://github.com/simonlartey/Instead-ai/actions/workflows/ci.yml/badge.svg)
![Coverage](https://img.shields.io/badge/coverage-%E2%89%A590%25-brightgreen)

Instead is an AI-powered local discovery platform that helps students, newcomers, and young professionals find businesses, services, and places that match their needs, budget, location, and preferences.

Rather than forcing users to translate natural needs into rigid keywords, Instead supports conversational discovery. A user can begin with a request such as:

> Find an affordable quiet café near campus where I can study.

Then continue naturally:

> Which one is closest?
>
> Only show places that are open now and rated at least 4.5.
>
> Find a barber for textured hair instead.

![Instead dashboard](docs/screenshot-dashboard.png)

> **Project status:** Active development

## Table of Contents

- [Overview](#overview)
- [Key Features](#key-features)
- [How It Works](#how-it-works)
- [Technology Stack](#technology-stack)
- [Project Structure](#project-structure)
- [Getting Started](#getting-started)
- [Configuration](#configuration)
- [Database Migrations](#database-migrations)
- [Running the Application](#running-the-application)
- [Testing and Quality Checks](#testing-and-quality-checks)
- [API Overview](#api-overview)
- [Deployment](#deployment)
- [Development Workflow](#development-workflow)
- [Security](#security)
- [Current Limitations](#current-limitations)
- [Roadmap](#roadmap)
- [Contributing](#contributing)
- [License](#license)

## Overview

Instead combines structured local-search constraints with conversational AI. The application interprets a user’s request, retrieves candidate places, applies hard filters, ranks the remaining results, and presents recommendations through an interactive dashboard.

The platform is designed around two core product areas:

1. **Personalized local discovery** — search for places using natural language, structured filters, location, and follow-up conversation.
2. **Student deals** — allow businesses to submit student offers and support moderation workflows before publication.

Behind both is a platform that finds what people look for and can’t get, shows it to local businesses, and lets them answer with an offer for a limited number of people. [What was tested](docs/evidence.md) has every result with its command and its limits, and [the threat model](docs/threat-model.md) says what is protected.

The codebase uses a modular Flask architecture with separate models, providers, repositories, schemas, services, routes, templates, and static assets.

## Key Features

### Natural-language local search

Users can describe what they need in ordinary language instead of selecting a fixed category first. Search requests may include preferences related to:

- place or service type;
- price level;
- current open status;
- minimum rating;
- maximum distance;
- location;
- atmosphere, purpose, and other qualitative preferences.

### Conversational follow-ups

Instead preserves the active search session and classifies follow-up messages into one of four actions:

- `answer_existing` — answer a question using the current recommendations;
- `refine_results` — merge additional constraints into the current search and retrieve updated results;
- `run_new_search` — search for a different kind of place while preserving relevant session context;
- `clarify` — ask a focused question when the follow-up is too ambiguous to act on safely.

A follow-up that only says "closer" or "cheaper" is handled without AI. In any follow-up that refines the results, these words always make the current limit stricter, and the other needs stay.

A follow-up that only adds known needs, such as "a place with wifi", is handled without AI too. The earlier request, its limits and the place it is near stay. A question such as "does it have wifi?" and a message with "not" or "without" still go to the assistant.

If the assistant's decision can't be used, for example because it names no change, a question is answered from the results on screen, and any other message starts a new search with the earlier request and the message together. If the assistant can't be reached, the answer says so, and the results stay. The log keeps the kind of error only.

### Searching near a named place

A request or follow-up such as "somewhere close to Logan Airport" is searched and measured from that place instead of the chosen location, and the answer says so with the address that was found. The place stays until the user names another one or asks for places near them. Words such as "near" do not set a limit in miles.

Each new place costs two Google requests: a text search for its ID, and a Place Details lookup of its location and address. The point is kept in the search session, so refining the results does not look it up again. If it cannot be found, distances stay measured from the chosen location and the answer says that instead.

### Structured, server-side filters

The backend validates and enforces structured filters for:

- `price_levels`;
- `open_now`;
- `minimum_rating`;
- `max_distance_meters`.

The dashboard supports multi-select filters and synchronizes visible filter state after conversational refinements.

### Result ranking and fallback handling

A request is read as a set of needs, and each place is checked against them:

- **Firm needs** are price, distance, minimum rating and open now. Price, distance and open now are read from the request by the assistant, and plain wording such as "within a mile" is also read without it, so these needs hold when the assistant fails. All four can be set with the dashboard filters or a follow-up, and a filter wins over the request. Places known to miss one are left out.
- **Soft needs** come from a fixed list, such as `quiet`, `outlets`, `vegan` and `late_night` (`app/models/soft_needs.py`). They never rule a place out.
- **A time other than now** is a firm need too. Each place is checked at that moment with its opening hours on its own clock, also across midnight (`app/services/opening_times.py`). Google's current hours, which include holidays, cover seven days. The regular hours are used after that. Missing hours are not known, and never closed. Plain times such as "past midnight", "until 1 am", "tonight after 10", "tomorrow at 9 am" and "24 hours" are read without AI (`app/services/time_reader.py`) and replace "open now". "Past midnight" means open for some time after midnight on the coming night. A follow-up keeps the time until it names another one or says "open now".
- Each need is **met**, **not met** or **unknown**. An unknown detail never counts as met, and does not rule a place out.

Places are ranked by the firm needs they meet and by being the right kind of place, then by how far they are past a distance limit, by matching words and soft needs, distance, and a rating that takes the number of reviews into account. Closed places come last when the user wants to go now. When no place meets every firm need, the closest ones are returned with a message that says what was missed.

Each result explains how it compares with every need, including the ones that are not confirmed. These reasons, and the answer above the results, are built from the place's details in the order shown, not written by AI. Google's place details do not cover needs such as quiet or outlets, so these are shown as not confirmed. Student tips are not used in ranking.

### Search-session continuity

An active search session stores:

- the original query;
- interpreted search intent;
- location;
- active filters;
- retrieved candidates;
- ranked results;
- conversation history;
- session identifier and creation time.

Sessions that were unused for two hours are removed. With `REDIS_URL` they are kept in Redis, so they survive a restart and work in every process. What came from Google is never saved there; a process that does not have the places looks them up again. Without `REDIS_URL` they are kept in memory.

This enables multi-step conversations without forcing the user to restart the search.

### Live and local provider modes

Provider abstractions support both development and production-style workflows:

- mock Places provider for deterministic local development and tests;
- Google Places provider for live local-business retrieval;
- fake assistant provider for development and automated tests;
- OpenAI assistant and conversation-decision providers for AI-backed behavior.

### Interactive discovery dashboard

The dashboard supports:

- result cards;
- map-based discovery;
- result counts and status messages;
- synchronized filters;
- conversational follow-ups;
- result replacement after refinements and new searches;
- place actions such as directions and external links when available;
- saved places that are stored with the account and appear on every device;
- named lists of saved places, such as "Date night";
- a compact view of saved places, without photos;
- requests for things that are hard to find nearby, which count in local demand only if the person agrees.

### Authentication

The application includes:

- Google OAuth;
- login and signup pages;
- session-based authentication;
- protected dashboard access;
- configurable administrative authorization.

### Student deals and moderation

The codebase includes models, schemas, services, and API routes for student deals, including:

- merchant deal submission;
- structured deal validation;
- deal URLs and business URLs;
- moderation states;
- administrative approval and rejection workflows.

### Reliability and validation

The application includes:

- strict request-schema validation;
- controlled provider error responses;
- provider abstractions for testability;
- logging for provider and orchestration failures;
- explicit request timeouts;
- validation of malformed AI decisions;
- unit and integration test coverage.

## How It Works

### Initial search flow

```text
User request
    ↓
Request validation
    ↓
Intent extraction
    ↓
Places retrieval
    ↓
Hard-filter enforcement
    ↓
Fallback handling
    ↓
Relevance ranking
    ↓
Assistant response generation
    ↓
Search-session creation
    ↓
Dashboard rendering
```

### Conversational follow-up flow

```text
Follow-up message
    ↓
Conversation orchestrator
    ↓
Decision provider
    ├── answer_existing
    ├── refine_results
    ├── run_new_search
    └── clarify
    ↓
Search or conversation update
    ↓
Session persistence
    ↓
Dashboard refresh
```

## Technology Stack

### Backend

- Python
- Flask
- Flask-SQLAlchemy
- Flask-Migrate / Alembic
- Flask-Dance
- OpenAI Python SDK
- Requests
- Gunicorn
- Go, for the events service
- A Python worker that turns events into totals

### Data

- PostgreSQL 16 with PostGIS, in development, tests and production
- Redis 7, with a stream that delivers demand events
- SQLAlchemy ORM

### Frontend

- HTML
- CSS
- JavaScript
- React and TypeScript, only for the business portal
- Jinja templates
- Google Maps JavaScript integration when configured

### External services

- OpenAI API
- Google OAuth
- Google Places API
- Google Maps JavaScript API

### Testing and delivery

- Pytest
- pytest-cov
- Flask test client
- GitHub pull-request workflow
- Heroku-compatible `Procfile`

## Project Structure

Generated files such as `__pycache__`, `.pyc` files, local databases, virtual environments, and environment files are intentionally omitted from this overview.

```text
instead-ai/
├── app/
│   ├── catalog/                 # What businesses offer, where and when
│   ├── offers/                  # Offers for a limited time, from draft to end
│   ├── demand/                  # Requests, consent, events, the worker and totals
│   ├── models/                  # Domain and database models
│   ├── oauth/                   # Google OAuth configuration
│   ├── providers/
│   │   ├── assistant/           # Fake and OpenAI assistant providers
│   │   └── places/              # Mock and Google Places providers
│   ├── repositories/            # Search-session repository abstractions
│   ├── routes/
│   │   ├── api/                 # Search, deals, and moderation APIs
│   │   ├── auth.py              # Authentication routes
│   │   └── main.py              # Page routes
│   ├── schemas/                 # Request validation and serialization
│   ├── services/                # Search, ranking, conversation, and deal logic
│   ├── static/
│   │   ├── css/
│   │   ├── images/
│   │   └── js/dashboard/        # One module for each part of the dashboard
│   ├── templates/               # Jinja templates
│   ├── authentication.py
│   ├── extensions.py
│   └── __init__.py              # Flask application factory
├── docs/
│   ├── evidence.md              # Every result, its command, and what does not work
│   ├── threat-model.md          # What is protected, from whom, and where that ends
│   ├── evaluation.md            # What the invented data can and can't show
│   ├── adr/                     # Architecture decisions
│   ├── audit.md                 # What existed before the platform work
│   ├── screenshot-dashboard.png # README product screenshot
│   ├── walkthrough-offers.md    # A whole offer, from the need to the counter
│   └── walkthrough-phase-1.md   # The path of one request, from the button to the total
├── infra/                       # Databases for development, the demo stack and the crash demo
├── migrations/                  # Alembic migration environment and revisions
├── portal/                      # Business portal, in React and TypeScript
├── services/events/             # Go service that saves measurements and delivers events
├── loadtest/                    # Measures the app with 100 invented people at once
├── simulation/                  # Makes invented towns. The app never uses it
├── tests/                       # Unit and integration tests
├── .env.example                 # Environment-variable template
├── .gitignore
├── .python-version
├── Dockerfile                   # Web app image
├── config.py                    # Application configuration
├── Procfile                     # Heroku release and web processes
├── pytest.ini                   # Pytest configuration
├── pyproject.toml               # Rules for Ruff and mypy
├── requirements.txt             # Python dependencies
├── requirements-dev.txt         # The same, with Ruff and mypy
├── run.py                       # Application entry point
└── README.md
```

## Getting Started

### Try the demo

You need [Docker](https://docs.docker.com/get-docker/) with Compose, and no API keys:

```bash
git clone https://github.com/simonlartey/Instead-ai.git
cd Instead-ai
docker compose -f infra/compose.demo.yaml up --build --detach --wait
```

Open http://localhost:8000/login and continue as one of the invented people. The places are invented too, and the demo makes no outside calls to Google or OpenAI. Maps and Google sign-in are off.

Stop the demo and keep its data:

```bash
docker compose -f infra/compose.demo.yaml down
```

Delete the demo data, to start again from nothing:

```bash
docker compose -f infra/compose.demo.yaml down --volumes
```

To fill the business portal, add invented demand for four weeks and look for gaps:

```bash
docker compose -f infra/compose.demo.yaml exec web flask --app run.py demo demand --people 60 --days 28
```

```bash
docker compose -f infra/compose.demo.yaml exec web flask --app run.py demand check --fix
```

```bash
docker compose -f infra/compose.demo.yaml exec web flask --app run.py daily
```

Then continue as Ada Example and you are in the business workspace. The switch at the top of the sidebar leads to the personal one and back, and the next sign-in starts where you were last (see [ADR 31](docs/adr/0031-workspaces.md)). Ada owns one invented business and manages another. Ben is staff and can only take codes there. Cleo has no business, so there is no switch. Dana is the admin, and checks who asks for a business (see [Businesses](#businesses)).

[From a need to the counter](docs/walkthrough-offers.md) goes through a whole offer with the three of them. This does it by itself and checks each step:

```bash
python3 infra/offer_story.py
```

The demo has its own containers, network and volumes (`instead-demo-postgres` and `instead-demo-redis`), so this command can't delete the development database. Always pass the demo file, because the same command with `infra/compose.yaml` deletes the development data.

### Try to break it

This starts a separate copy, adds invented demand, kills the relay and the worker at the worst moments, wipes Redis, and then compares every total with a direct count of the events. It needs only Docker and Python, takes a few minutes and deletes its copy at the end:

```bash
python3 infra/crash_demo.py
```

The second one kills the messenger while it writes, and PostgreSQL while 60 people claim 10 places and while codes are taken. Then it checks that everybody still has what they were told, and that a deleted person does not come back when old events are sent again:

```bash
python3 infra/crash_offers.py
```

The third one breaks the copy and repairs it with the [runbook](docs/runbook/README.md). It runs every command of the runbook as it is written, with a full restore after the disk is lost:

```bash
python3 infra/check_runbook.py
```

With `--keep` each copy stays, and the script says how to open its admin page. [The walkthrough](docs/walkthrough-phase-1.md) explains what happens.

### Develop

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

The [events service](services/events/README.md) and its worker are optional. Without them, finished searches are not counted and demand events wait in PostgreSQL.

### Move from an earlier SQLite version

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

## Configuration

Configuration is loaded from environment variables through `config.py`. Never commit a populated `.env` file.

| Variable | Required | Default | Purpose |
|---|---:|---|---|
| `APP_ENV` | No | None | `development`, `test`, `demo` or `production`. The app does not start with any other value. |
| `FLASK_ENV` | No | None | `production` has the same effect as `APP_ENV=production`. The `Procfile` sets it. |
| `SECRET_KEY` | Production and demo | Development fallback | Signs Flask session data. Use a strong random value in production, where the app does not start without one. |
| `DEMAND_CODE_KEY` | Production and demo | Development fallback | Makes the codes that stand for people in demand events. Use a strong random value that differs from `SECRET_KEY`. If it changes, events saved earlier can't be found when someone stops sharing, and stay until they are 30 days old. |
| `DATABASE_URL` | Yes | None | PostgreSQL connection string. The app does not start without one. |
| `REDIS_URL` | No | None | Redis connection string. Needed for more than one process. Holds the counts of the request limits ([ADR 24](docs/adr/0024-shared-limits.md)) and the open chats ([ADR 25](docs/adr/0025-shared-chats.md)). Without it, both are in memory. |
| `WEB_CONCURRENCY` | No | `1` | How many processes gunicorn starts. The app reads it too, to share the limits fairly when Redis stops. |
| `EVENTS_SERVICE_URL` | No | None | Address of the [events service](services/events/README.md). Without it, finished searches are not counted. |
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

`python -m flask --app run.py demo mark` marks an empty database as a demo. The mark can't be changed or removed, and a server refuses to start when its environment and database don't match. [ADR 6](docs/adr/0006-isolated-demo.md) explains why.

For live AI and place retrieval:

```env
PLACES_PROVIDER=google
PLACES_API_KEY=your-google-places-key
MAPS_JAVASCRIPT_API_KEY=your-google-maps-key

ASSISTANT_PROVIDER=openai
OPENAI_API_KEY=your-openai-key
ASSISTANT_MODEL=your-configured-model
```

## Database Migrations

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

## Running the Application

### Development server

```bash
python run.py
```

### Production-style local server

```bash
gunicorn run:app
```

### Health and logs

- `GET /health/live` answers when the process runs.
- `GET /health/ready` answers 200 when the database can be used, and 503 otherwise. If Redis has stopped, the app goes on and the answer says `"without": "redis"`.
- `GET /metrics` shows requests, times, database use and the work that waits for the workers, for Prometheus, to whoever sends `Authorization: Bearer <METRICS_TOKEN>`. Without that setting it answers 404. [ADR 23](docs/adr/0023-metrics.md) lists the numbers.

`python3 -m loadtest` measures the app with 20, 50 and 100 people at once ([docs/load-tests.md](docs/load-tests.md)).

Logs are JSON, one line for each request, with the method, route, status, duration and request id. The id is also in the `X-Request-ID` response header. Logs leave out search text, email addresses, full URLs and the messages of exceptions.

### When something is wrong

[The runbook](docs/runbook/README.md) has one page for each problem: a stopped service, waiting work, a lost disk, a leaked secret. It also says how to make a backup and restore it.

### Security headers

Each answer tells the browser to load code only from Instead, and the dashboard also allows Google's map and photos. So don't write scripts, styles or `onclick` into a template. A request can have up to 64 KB. See [ADR 28](docs/adr/0028-security-headers.md).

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

## Testing and Quality Checks

The tests need the PostgreSQL and Redis from `infra/compose.yaml`. They use the separate `instead_test` database and Redis database 1, never your development data:

```bash
docker compose -f infra/compose.yaml up --build --detach --wait
pytest
```

Run a focused test module:

```bash
pytest tests/test_search_api.py -q
```

Run a single test:

```bash
pytest tests/test_search_api.py::test_search_session_supports_multi_step_conversation_flow -q
```

Generate a coverage report:

```bash
pytest --cov=app --cov-report=term-missing
```

Check the style and look for likely mistakes with Ruff, and check types with mypy. GitHub runs the same:

```bash
python -m pip install -r requirements-dev.txt
ruff check .
mypy
```

`pyproject.toml` holds the rules, and says which older code is not checked for types yet.

To use another PostgreSQL, set `TEST_DATABASE_URL` to an empty throwaway database, because the tests drop their tables. `TEST_REDIS_URL` sets another Redis.

The business portal has its own checks, in [portal/README.md](portal/README.md).

Check a running demo the way a visitor uses it:

```bash
python infra/check_demo.py
```

Use it in a real browser, on a laptop and a phone. The tests take an offer from the need to the counter with three people, go through the dashboard, and look at each page with [axe](https://github.com/dequelabs/axe-core) for the rules of WCAG 2.2 AA. A page that reports an error fails, also if the security headers refused something. They need the demo with invented requests (`demo demand --people 60 --days 28`, then `daily`), as in the CI job:

```bash
cd browser
npm ci
npx playwright install chromium
npm test
```

Without `INSTEAD_URL` they use http://localhost:8000. Wait a minute between two runs, because the request limits count here too.

axe finds only some of the barriers, so this is no proof that everybody can use the app. One known fault is left out, in `browser/tests/accessibility.spec.js`: white on the gold of some buttons has a contrast of 2.9 instead of 4.5.

Compile Python modules:

```bash
python -m compileall app
```

Check dashboard JavaScript syntax:

```bash
for file in app/static/js/dashboard/*.js; do node --check "$file"; done
```

Check for whitespace errors:

```bash
git diff --check
```

Recommended pre-commit verification:

```bash
python -m compileall app
for file in app/static/js/dashboard/*.js; do node --check "$file"; done
pytest
git diff --check
git status
```

### Search scores

Score search on an invented town, without a network connection or API key:

```bash
python -m evaluation
```

The test set in `evaluation/data` has 60 places, 86 student tips and 40 questions. Everything in it is made up. It prints, for each question and overall:

- **NDCG@5:** how close the first five results are to the best possible order (1.0 is perfect).
- **Firm needs:** the share of a question's firm needs, such as "open now" or "vegan", met by the first three results. Few places meet every need, so the best possible share is printed too.
- **Time:** how long the app takes to search, without Google or OpenAI.

A place is graded 2 if it meets every need, 1 if it meets every firm need, and 0 otherwise. Some tips are misleading on purpose, such as "This used to have outlets".

CI runs `python -m evaluation --check`, which fails if a score is below `evaluation/baseline.json`. After an intended change, run `python -m evaluation --save-baseline`.

Ten questions are held out, but they have been used before. Thirteen newer ones are sealed. Score them only to confirm a finished change, so that search is not tuned to them. The command writes each use into `evaluation/data/sealed.json`:

```bash
python -m evaluation --sealed "what was changed"
```

Limits:

- The AI step is not run. Each question includes the structured request that the AI would ideally return, so mistakes in that step are not measured.
- The town has no opening times as text, so "late night" is never confirmed in the scores.
- Google is not called. Every question ranks the whole town, while Google would return at most 10 places that already fit the request. Scores are for comparing versions of the ranking, not for describing live results.

The test suite covers application setup, authentication, OAuth, providers, schemas, filtering, ranking, search sessions, conversational actions, student deals, moderation, error handling, and multi-step integration flows.

## API Overview

The primary search blueprint is exposed under `/api/v1`. Search, discovery and place-photo endpoints require a signed-in session and return `401` without one. They are rate limited per user and return `429` when a limit is reached.

### Start a search

```http
POST /api/v1/search
Content-Type: application/json
```

Example request:

```json
{
  "query": "Affordable barber near campus",
  "location": {
    "latitude": 43.6591,
    "longitude": -70.2568
  },
  "filters": {
    "price_levels": [1, 2],
    "open_now": true,
    "minimum_rating": 4.5,
    "max_distance_meters": 5000
  }
}
```

Example response shape:

```json
{
  "search_id": "search-session-uuid",
  "query": "Affordable barber near campus",
  "result_count": 3,
  "results": [],
  "assistant_response": "I found several options that match your request.",
  "filter_status": {
    "mode": "exact",
    "title": null,
    "message": null
  }
}
```

### Retrieve a search session

```http
GET /api/v1/search/{session_id}
```

### Continue a search conversation

```http
POST /api/v1/search/{session_id}/continue
Content-Type: application/json
```

Example request:

```json
{
  "message": "Only show places that are open now"
}
```

Possible response actions:

```text
answer_existing
refine_results
run_new_search
clarify
```

Result-changing actions return updated results, active filters, result counts, and filter status while preserving the same session.

### Discovery endpoint

```http
POST /api/v1/discovery
Content-Type: application/json
```

Returns one collection (`trending`, `students` or `hidden-gems`) for a location:

```json
{
  "collection": "students",
  "location": {"latitude": 44.5520, "longitude": -69.6317}
}
```

The dashboard requests each collection when it scrolls into view. Results are not stored on the server, because Google does not allow its place details to be kept.

`POST /api/v1/discovery/photos` takes the same `location` and returns a photo reference for each card at the top of the page (`eat`, `relax`, `explore` and `shop`), or `null` when no photo is found. The dashboard requests them when Discover is opened.

### Place-photo proxy

```http
GET /api/v1/place-photo
```

This endpoint retrieves configured place photos without exposing provider implementation details directly in the frontend.

### Lists of saved places

A person can have up to 20 lists, and a saved place can be in several. Every response holds all lists of the signed-in user, as `{"lists": [{"id": 1, "name": "Date night", "place_ids": ["..."]}]}`.

- `GET /api/v1/saved-lists` returns the lists by name.
- `POST /api/v1/saved-lists` makes a list from `{"name": "..."}` and also returns its `created_id`.
- `PATCH /api/v1/saved-lists/<id>` renames a list.
- `DELETE /api/v1/saved-lists/<id>` deletes a list. Its places stay saved.
- `POST /api/v1/saved-lists/<id>/places` adds saved places, and `/places/remove` takes them out, as `{"place_ids": ["..."]}`.

The database itself keeps a list to places that its owner saved. Removing a saved place takes it out of every list.

### Saved places

Saved places belong to the signed-in account, up to 100 per person. Only the Google place ID and the time it was saved are stored. IDs are sent in the request body as `{"place_ids": ["..."]}`.

- `GET /api/v1/saved-places` returns the saved IDs, newest first.
- `POST /api/v1/saved-places` saves places. Repeating a request is safe.
- `POST /api/v1/saved-places/remove` removes places.
- `POST /api/v1/saved-places/details` looks up at most 25 saved places. Places that cannot be loaded are listed under `unavailable`. With the Google provider, each place is one paid request. A place comes with at most one photo reference, which the dashboard loads through the place-photo proxy.

### Demand requests

A signed-in person can ask for something that is hard to find near them. Every choice comes from a fixed list, so nobody can write a name, an address or anything else about a person.

- `GET /api/v1/communities` returns the areas where the person can ask. The page picks the one around the chosen location, so the location itself is not sent.
- `POST /api/v1/needs` saves a request. Asking again for the same thing returns the open request.
- `GET /api/v1/me/needs` returns the person's requests, and `POST /api/v1/me/needs/<id>/cancel` cancels one.
- `POST /api/v1/search-feedback` takes a search's `session_id`, a `community_id` and `found` as `true` or `false`. It returns choices that suit a request.
- `GET` and `PUT /api/v1/me/consents` show and change `demand_sharing`, which is off by default and separate from sharing search text.

With demand sharing on, a request, an answer or a finished search also saves a demand event. For a search, only what matches the fixed lists is saved, never the words. The event has fixed choices, an area and a time. A code made with `DEMAND_CODE_KEY` stands for the person, so that one person counts once. The fake assistant names no category, so with it every search counts as “other”. Turning sharing off deletes those events, and so does cancelling a request. Events are deleted within 30 days, and requests after 180. [ADR 5](docs/adr/0005-consent-and-privacy.md) explains the choices, and [ADR 3](docs/adr/0003-outbox-and-redis-streams.md) explains how each event becomes part of a total.

An area for real people is added with a command. Totals about fewer people than its smallest group, 11 or more, are never shown:

```bash
python -m flask --app run.py community add "Waterville, ME" --latitude 44.552 --longitude -69.6317 --radius-km 15
```

`demo seed` adds an area for the invented people. Real and invented areas are never mixed, and a database marked as a demo refuses real ones.

Accounts in `USAGE_VIEWER_EMAILS` can see the totals. Everyone else gets 404:

- `GET /api/v1/admin/demand` returns one area on one finished day, chosen with `community_id` and `day`. Requests, "not found" answers and finished searches are separate. A total under the smallest group is `not_enough_data`, like zero, and others are rounded down.
- `GET /api/v1/admin/jobs` returns how many events wait, were sent, were handled and failed, and the age of the oldest unfinished one.
- `/admin/demand` shows both. To see it with invented numbers in development, run `python -m flask --app run.py demo demand` while the worker runs.

### Catalog

The catalog holds what local businesses offer: a category, a price, needs, opening hours and where. Owners change it in the business API below, and the app compares it with demand. [ADR 7](docs/adr/0007-catalog.md) explains the choices.

- It holds only invented data and what owners enter themselves. **Nothing from Google may be saved in it.**
- What is missing or older than `CATALOG_FRESH_DAYS` is "not known", and never "no". A real area starts with an empty catalog, which says nothing about what exists there.
- `demo seed` adds a few invented businesses, with gaps on purpose.

See how much is known in each area. This only reads:

```bash
python -m flask --app run.py catalog check
```

### Businesses

Owners, managers and staff of a business sign in like everybody else. What each may do is checked with every request, from the session and the database. [ADR 12](docs/adr/0012-business-access.md) explains it. Behind that check, PostgreSQL hides the private rows of all other businesses ([ADR 22](docs/adr/0022-tenant-rows.md)).

A person can ask to become the owner of a business, or to add a new one. An admin (`ADMIN_EMAILS`) checks that they can be reached there before approving. [ADR 30](docs/adr/0030-business-requests.md) explains how, and what the check can’t show.

- `GET` and `POST /api/v1/me/business-requests` list the person’s own requests and send one. `GET .../matches` finds businesses of an area by name.
- `POST /api/v1/me/business-requests/<id>/code` enters the code that the business was given, and `POST .../<id>/withdraw` takes the request back.
- `GET /api/v1/admin/business-requests` lists the open ones. `POST .../<id>/code` makes the code, and `POST .../<id>/approve` or `.../<id>/reject` decides.

The pages are `/register-business`, "Add your business" in the profile menu, and `/admin/businesses` for admins.

Commands do the same without a request. Add a business with one location to an area. Then add a person who has signed in before, change the role by adding them again, or remove them:

```bash
python -m flask --app run.py business add 1 "Real Diner" --latitude 44.55 --longitude -69.63
python -m flask --app run.py business list
python -m flask --app run.py business add-member 1 owner@example.com --role owner
python -m flask --app run.py business remove-member 1 owner@example.com
```

- `GET /api/v1/me/businesses` returns the person's businesses with role and permissions, and the one they used last.
- `PUT /api/v1/me/workspace` with a `business_id`, or `null` for the personal workspace, remembers where the person is. Sign-in leads there. [ADR 31](docs/adr/0031-workspaces.md) explains who starts where.
- `GET /api/v1/businesses/<id>/opportunities` returns what is missing in the area, for owners and managers. Choose with `category` and `time_window`, and page with `limit` (at most 50) and `cursor`.
- `GET /api/v1/businesses/<id>/opportunities/<opportunity id>` adds the offers that were compared, the weeks and related groups.
- `GET /api/v1/businesses/<id>/demand` returns the weekly demand of each category in the area, and how well the known offers cover it on weekdays and weekends. [ADR 32](docs/adr/0032-area-demand.md) says what each number means.
- `GET /api/v1/businesses/<id>/catalog` returns the own locations with hours and offers.
- `POST .../catalog/offers`, and `PUT` or `DELETE .../catalog/offers/<offer id>`, change the offers. `PUT .../catalog/locations/<location id>/hours` replaces the hours of a week and of special days. [ADR 14](docs/adr/0014-catalog-changes.md) explains versions and repeated requests.
- `GET` and `POST .../members`, and `PUT` or `DELETE .../members/<user id>`, manage the team, for owners only. [ADR 15](docs/adr/0015-business-team.md) explains why an owner always stays.
- `GET` and `POST .../offers`, `PUT .../offers/<offer id>` and `POST .../offers/<offer id>/actions` write an offer for an opportunity and take it from a draft to its end. An admin reads the offers of real businesses first, at `/api/v1/admin/offers`. [ADR 16](docs/adr/0016-offer-steps.md) explains the steps.
- `GET /api/v1/me/offers` lists the offers for something that the signed-in person asked for, and `PUT` or `DELETE .../<offer id>/interest` says "I would want this" or takes it back. `GET` and `PUT /api/v1/me/messages/agreement` turn messages about offers on or off, which is off at first. [ADR 17](docs/adr/0017-interest.md) explains both.
- `POST /api/v1/me/offers/<offer id>/claims` keeps one place of a published offer for 48 hours, and `POST /api/v1/me/claims/<claim id>/cancel` gives it back. Sending the same `request_id` again is safe. [ADR 19](docs/adr/0019-claims.md) explains why there are never too many.
- `POST /api/v1/me/claims/<claim id>/code` shows a new code for a place, and `POST /api/v1/businesses/<id>/redemptions` lets the people of that business take it once. [ADR 20](docs/adr/0020-redemption.md) explains the code.
- `GET /api/v1/businesses/<id>/offers/<offer id>/results` shows how many people were told, claimed a place and came, and the need before and after. [ADR 21](docs/adr/0021-results.md) says what these numbers can’t show.
- `GET /api/v1/me/messages` lists what the person was told about offers, and `POST .../messages/read` marks it as read up to one message. [ADR 18](docs/adr/0018-messages.md) explains how nobody is told twice, or after they stopped.

Messages are made by their own worker. Without it, jobs wait in PostgreSQL. Give it its database role once, and start it:

```bash
MESSENGER_DATABASE_PASSWORD=local-only python -m flask --app run.py messages set-up-role
docker compose -f infra/compose.yaml up --build --detach --wait messenger
```

`python -m flask --app run.py messages retry` tries jobs again that failed five times.

The page at `/business` opens with an overview of the gaps, the demand and the own offers. "Market" compares each gap with the business, and owners and managers change what they sell and their opening hours under "Catalog". They write, publish and end offers for a limited time under "Offers", starting from a gap. An offer of a real business first waits for an admin (`ADMIN_EMAILS`) at `/admin/offers`. Owners add and remove people under "Team". It has to be built once, see [portal/README.md](portal/README.md).

Everyone else gets the same 404 as for a business that doesn't exist. Numbers of people are rounded down, and `null` if they are too small.

### Invented towns

`simulation/` makes two invented towns with businesses, people and demand, and a separate answer key. They test the parts that find gaps between demand and supply. [docs/evaluation.md](docs/evaluation.md) explains what they can and can't show.

```bash
python -m simulation make --profile demo
python -m simulation load simulation-data/demo-1
python -m simulation remove
```

- `make` only writes files. The profiles are `tiny` (456 events), `demo` (13,000) and `bench` (104,049), and `--seed` gives another town.
- `load` adds the towns to a development, test or demo database, never to a real area. Repeating it changes nothing.
- `remove` deletes both towns and everything in them, and nothing else. Do this before you load another profile.

Nothing is loaded by itself.

`app/needs/` reads what an invented sentence asks for. `python -m evaluation.reading` scores it, a separate container saves it together with the meaning as a vector ([ADR 9](docs/adr/0009-sentence-vectors.md)), and the web app does not use it yet. `flask needs group` then puts similar sentences into groups ([ADR 10](docs/adr/0010-groups.md)).

`flask daily` does the work of one day: it groups new sentences, decides what is missing ([ADR 8](docs/adr/0008-gaps.md)) and ranks it ([ADR 11](docs/adr/0011-opportunities.md)). It can run again at any time. The daily worker runs it each night, after deleting what is too old ([ADR 26](docs/adr/0026-daily-work.md)):

```bash
docker compose -f infra/compose.yaml up --build --detach --wait daily
```

`flask demand trends` shows how demand changes from week to week.

### Usage counts

Instead counts activity per account per day, without search text or place IDs. Place actions are also counted per place per week, without an account. Search text is saved only for users who turn on sharing, and is stored without an account, session, location or exact date.

- Search text is deleted within 30 days and counts after one year. The daily worker deletes them, and so does the first request of each day.
- `POST /api/v1/usage/place-actions` counts an action on a place.
- `PUT /api/v1/usage/search-text-sharing` turns sharing on or off.
- `/admin/usage` shows the totals to accounts in `USAGE_VIEWER_EMAILS`.

### Deleting an account

`DELETE /api/v1/account` deletes the signed-in account with everything about the person, in one transaction, and signs out. The profile menu has it under “Delete my account”. The only owner of a business has to make somebody else an owner first. [ADR 27](docs/adr/0027-delete-account.md) says what is kept.

After restoring a backup, delete the accounts again that came back with it. The first request to the app does it too:

```bash
python -m flask --app run.py accounts delete-again
```

### Student-deal endpoints

The project includes API modules for student-deal submission and moderation. Refer to:

```text
app/routes/api/deals.py
app/routes/api/deal_moderation.py
```

for the currently registered request paths, authorization requirements, and response schemas.

## Deployment

The included `Procfile` is compatible with Heroku-style deployments:

```procfile
release: flask --app run.py db upgrade
web: gunicorn run:app --threads 8 --timeout 60
```

It runs one process. For more, set `WEB_CONCURRENCY` and `REDIS_URL`, so that they share the request limits and chats ([ADR 25](docs/adr/0025-shared-chats.md)).

The release process applies database migrations before the web process starts.

### Production requirements

Before deploying, configure at minimum:

- a strong `SECRET_KEY`, for example from `python -c "import secrets; print(secrets.token_hex(32))"`;
- a different `DEMAND_CODE_KEY`, made the same way. Keep it, because it finds what someone shared when they stop sharing;
- `DATABASE_URL` for PostgreSQL;
- live provider credentials when live providers are enabled;
- Google OAuth credentials when authentication is enabled;
- administrative access settings;
- `FLASK_ENV=production`, if the app is not started from the `Procfile`.

### Deployment verification

After deployment:

1. confirm migrations completed successfully;
2. verify the landing page and authentication flow;
3. test an initial search;
4. test an existing-result question;
5. test a conversational refinement;
6. test a conversational new search;
7. verify map and place-photo behavior;
8. verify student-deal authorization and moderation where enabled;
9. review application logs for provider or migration errors.

## Development Workflow

Direct commits to `main` are protected. Use a feature branch and pull request for every change.

### Create a branch

```bash
git checkout main
git pull origin main
git checkout -b feature/your-feature-name
```

### Make focused changes

Keep commits small and avoid mixing unrelated concerns.

```bash
git add <changed-files>
git diff --cached --check
git diff --cached --stat
git diff --cached
git commit -m "feat(scope): describe the change"
```

### Push and open a pull request

```bash
git push -u origin feature/your-feature-name
```

Open a pull request into `main`, link the related issue, document the change, and include verification results.

### Commit convention

Use conventional, scoped commit messages:

```text
feat(search): support conversational refinement
fix(search): add timeout to decision client
test(search): cover conversational search flow
refactor(search): extract search execution
docs(readme): update project documentation
```

Common prefixes:

- `feat` — new user-facing or internal capability;
- `fix` — defect correction;
- `test` — test-only changes;
- `refactor` — structural change without intended behavior change;
- `docs` — documentation;
- `chore` — maintenance or tooling.

## Security

- Never commit `.env`, API keys, OAuth secrets, database credentials, or private tokens.
- Use a strong random `SECRET_KEY` in production.
- Keep production database credentials restricted to the application environment.
- Validate all client input and external-provider output.
- Avoid logging full conversation content, secrets, precise personal data, or unnecessary identifiers.
- Keep OAuth callback validation enabled.
- Use HTTPS in production.
- Do not enable `OAUTHLIB_INSECURE_TRANSPORT` outside local development.
- Rotate credentials immediately if they are exposed.
- Review dependency updates and provider SDK changes before deployment.
- Treat moderation endpoints as privileged operations and verify authorization in tests.

To report a security issue, email [larteysimon124@gmail.com](mailto:larteysimon124@gmail.com) privately rather than opening a public issue containing exploit details or credentials.

## Current Limitations

Instead is under active development. Current limitations include:

- active conversational search sessions use an in-memory repository and do not survive process restarts;
- recommendation quality depends on the configured provider and the completeness of provider data;
- semantic vector retrieval and an Instead-owned place-attribute corpus are not yet implemented;
- behavioral personalization and learning-to-rank are not yet implemented;
- retries, structured search analytics, and provider-latency monitoring are planned improvements;
- availability and quality of live place photos, ratings, prices, and opening hours depend on upstream data.

## Roadmap

### Phase 1 — Search correctness and reliability

- [x] Functional multi-select filters
- [x] Structured server-side filter state
- [x] Hard-filter enforcement
- [x] Conversational follow-up classification
- [x] Fresh retrieval for conversational refinements
- [x] Provider error handling
- [x] OpenAI request timeout
- [ ] Structured search analytics
- [ ] Bounded retry handling
- [ ] Provider-latency monitoring

### Phase 2 — Retrieval quality

- [ ] Multi-query Places retrieval
- [ ] Candidate deduplication
- [ ] Continuous distance scoring
- [ ] Bayesian rating-confidence scoring
- [ ] Exclusion of dismissed results
- [ ] Repeated-search caching

### Phase 3 — Semantic differentiation

- [ ] Instead-owned place-attribute corpus
- [ ] PostgreSQL `pgvector`
- [ ] Query and evidence embeddings
- [ ] Semantic retrieval
- [ ] Reciprocal Rank Fusion
- [ ] Evidence-grounded recommendation explanations

### Phase 4 — Personalization and evaluation

- [ ] Click, save, direction, and dismissal events
- [ ] User preference profiles
- [ ] Personalized reranking
- [ ] Ranking-quality metrics
- [ ] Learning-to-rank experiments after sufficient data exists

## Contributing

Contributions are welcome through GitHub issues and pull requests.

Before submitting a change:

1. search existing issues and pull requests;
2. open or link an issue for non-trivial work;
3. create a focused branch;
4. follow the project’s modular architecture;
5. add or update tests;
6. run all quality checks;
7. document behavior and configuration changes;
8. submit a pull request into `main`.

A contribution should not be considered complete until its tests pass and its documentation accurately describes any new configuration, endpoint, migration, or user-visible behavior.

## License

Copyright © 2026 Simon Lartey. All rights reserved.

This project is proprietary and is not open source. No permission is granted to use, copy, modify, or distribute its contents without prior written authorization from the copyright holder.
