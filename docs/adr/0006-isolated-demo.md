# 6. Run the public demo as a separate environment

**Status:** Accepted, December 2026

## Problem
Reviewers should be able to try every role without a Google account. A sign-in that skips Google must never reach real accounts.

## Options
1. A demo mode inside the real app.
2. A separate environment with its own data and secrets.

## Decision
Option 2. The demo has its own database, Redis, network and secret keys. It holds only synthetic data and makes no outside calls.

The app refuses to start as a demo unless all four agree:
1. The environment is set to `demo`.
2. The database carries a permanent `demo` mark, written when it was created. The real app refuses a database with this mark.
3. The database has no live community, and a constraint prevents one.
4. No Google or OpenAI key is present.

Each visitor gets a private copy of a small invented town, deleted after 24 hours, and can act as a student, owner or staff member. Admin pages are not available.

## Consequences
- A second environment to host and update.
- Demo sign-in is also available in local development, and nowhere else.
