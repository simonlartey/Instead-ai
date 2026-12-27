# Testing

How to check a change. GitHub runs the same checks for each pull request.

## Tests and checks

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

The business portal has its own checks, in [portal/README.md](../portal/README.md).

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

## Search scores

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

## Crash tests

This starts a separate copy, adds invented demand, kills the relay and the worker at the worst moments, wipes Redis, and then compares every total with a direct count of the events. It needs only Docker and Python, takes a few minutes and deletes its copy at the end:

```bash
python3 infra/crash_demo.py
```

The second one kills the messenger while it writes, and PostgreSQL while 60 people claim 10 places and while codes are taken. Then it checks that everybody still has what they were told, and that a deleted person does not come back when old events are sent again:

```bash
python3 infra/crash_offers.py
```

The third one breaks the copy and repairs it with the [runbook](runbook/README.md). It runs every command of the runbook as it is written, with a full restore after the disk is lost:

```bash
python3 infra/check_runbook.py
```

With `--keep` each copy stays, and the script says how to open its admin page. [The walkthrough](walkthrough-phase-1.md) explains what happens.
