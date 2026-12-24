# 1. Keep the Flask app and add demand modules beside it

**Status:** Accepted, December 2026

## Problem
Instead is growing from local search into a platform that finds unmet demand and helps businesses respond. The current app has working search, sign-in, tips, deals and tests.

## Options
1. Rewrite as several services.
2. Keep one Flask app and add new modules, with separate processes only where the work differs.

## Decision
Option 2. New code lives in `app/demand/`. Search stays where it is and only sends an event when a search finishes. Slow or high-volume work runs outside the web process (see records 2 and 3).

## Consequences
- Existing features and tests keep working throughout.
- Modules share one database, so the boundaries between them must be kept by review and tests, not by the network.
- Only Alembic, in this app, changes the database schema.
