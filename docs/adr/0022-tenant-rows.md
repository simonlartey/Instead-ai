# 22. The database hides the rows of other businesses

**Status:** Accepted, December 2026. Follows [ADR 12](0012-business-access.md) and [ADR 16](0016-offer-steps.md).

## Problem
Each query of a business has to name the business. The tests try every route with somebody else's owner, but a query that is written next year can still forget it. For drafts, claims and codes, one such mistake would show the rows of a competitor.

## Decision
**A second line in PostgreSQL, behind the check that exists.** `check_access` still decides who may open a route. Once it says yes, the rest of the request runs as the role `instead_business`, for one business:

```sql
SELECT set_config('app.business_id', '7', true), set_config('role', 'instead_business', true)
```

- **For one transaction only.** Both settings end with the commit or the rollback, so a connection never goes back to the pool with the business of somebody else. A new transaction in the same request sets them again.
- **Rules on eight tables:** members, changes, offers, claims, redemptions, interest, messages and the jobs for messages. Without a business, no row fits.
- **Reading and writing.** A row of another business can't be found, changed or added.
- **Few rights.** The role can't read what people asked for, their agreements or saved places at all. Not even a query with a mistake can show them.
- **A new table has to choose.** A test fails if a table with a business or an offer has no rule and is not on the list of public ones.

## Why a role that nobody signs in with?
[ADR 16](0016-offer-steps.md) expected a second sign-in for the app that owns no tables. That would need a new password and new settings in every installation. Changing the role inside a transaction gives the same rules without either: the rules count for the role, even if the app signs in as a superuser, as it does locally.

The price: whoever can run any SQL they like can also change the role back. This protects from a forgotten filter, not from SQL injection. SQLAlchemy's parameters are there for that.

## What is not covered
- **The routes of people (`/api/v1/me`)**, the review by an admin, and the commands. They work across businesses by design, and still depend on their own checks.
- **The catalog.** Its offers and hours are what anybody sees in the shop. The role could change those of another shop, so only the code prevents that.
- **Names and emails.** The role can read all of `users`, because a member is added by email.
- **The workers.** They have their own roles with few rights.

## How do we know?
Tests fill all eight tables and then ask each one without naming a business. The shop sees its rows, and a rival in the same town sees only its own membership. Others change a route on purpose so that it forgets the business, try to write rows for somebody else, and check that the role is gone after a commit, a rollback and an error.

**Cost:** one more round trip in each transaction. On one machine a list of offers took 0.56 ms instead of 0.40 ms (median of 1,500, three times). With a database further away it costs one more trip through the network.

## Consequences
- The migration makes the role. A superuser or an owner with `CREATEROLE` can do that. For an owner with fewer rights the migration stops, changes nothing and says what an administrator has to run once. The same is true if the role was made for another database on that server.
- A new table or a new kind of change needs a right for the role in its migration. If it is forgotten, the route fails instead of showing too much.
