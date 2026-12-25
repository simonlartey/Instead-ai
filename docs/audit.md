# Audit before the demand platform

December 2026. Audited at commit `57231c9`.

## Baseline

| Check | Result |
| --- | --- |
| Tests | 762 passed on PostgreSQL 16 and on SQLite |
| Line coverage | 98% (CI requires 90%) |
| Migrations | 8, in one line. Up, down to empty and up again |
| Search score, 30 questions in a fictional town | NDCG@5 0.668. Firm needs met in the top 3: 60%, where 81% is the best possible |

Not checked: live Google Places and OpenAI answers. The 10 held-out questions have been used once, so later work needs new ones.

## How a search works

1. The dashboard calls `POST /api/v1/search`.
2. The route checks sign-in, rate limit and input.
3. `SearchService` asks the assistant to read the needs, and `build_search_intent` validates each field.
4. The places provider returns candidates.
5. `PlaceFilter`, `PlaceRelevanceRanker` and `match_explainer` filter, rank and explain them.
6. The conversation stays in memory for two hours.
7. `UsageService.record_search` counts the search.

## Findings

| Finding | Status |
| --- | --- |
| A signed-in person could open another person's chat if they had its id | Fixed |
| Production could start with the default `SECRET_KEY` | Fixed |
| Flask, python-dotenv and pytest had published security problems | Updated |
| Errors while reading a search were hidden | Now logged, without the search text |
| Sign-in needs Google keys, so a new copy can't be tried | Phase 1: demo sign-in |
| Some needs are free text from AI | Phase 1: events accept fixed values only |
| No request ids, structured logs or health checks | Phase 1 |
| Rate limits and chats are in memory, so only one web process can run | Phase 4: both in Redis |
| Browsers got no limits on what a page may load, and requests had no largest size | Phase 4: security headers and 64 KB |
| Accounts can't be deleted in the app | Phase 4: in the profile menu, also after a restore |

## What changes

| Today | Decision |
| --- | --- |
| Search, ranking, reasons, evaluation, sign-in, tips, deals, saved places | Retain |
| Reading needs, usage dashboard, privacy page, CI | Extend |
| SQLite for local work | Replace with PostgreSQL |
| In-memory chats and rate limits | Replace with Redis in Phase 4 |
| Unused password sign-up code | Defer, then remove |
| `dashboard.js` | Split into modules in Phase 4, without a change to see |

The reasons are in [`adr/`](adr/).
