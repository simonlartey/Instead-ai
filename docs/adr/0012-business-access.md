# 12. Check the membership on every request to a business

**Status:** Accepted, December 2026

## Problem
Owners, managers and staff share one app with students and with each other's competitors. A person can belong to two businesses with different roles. Nobody may reach the data of a business by guessing its ID, or by sending another role.

## Who may do what?
`app/businesses/permissions.py` is the only place that says it. What is not listed is not allowed, also for a role that nobody knows.

| Permission | Owner | Manager | Staff |
|---|---|---|---|
| `see_opportunities` | Yes | Yes | No |
| `edit_catalog` | Yes | Yes | No |
| `manage_offers` | Yes | Yes | No |
| `manage_team` | Yes | No | No |
| `redeem_offers` | Yes | Yes | Yes |

Staff can only take codes at the counter ([ADR 20](0020-redemption.md)).

## How is it checked?
- **Before the route runs.** One check runs for each route of `/api/v1/businesses/`. A route names its permission with `@requires(...)`. If it names none, it is denied, and a test fails too.
- **From the session and the database.** The person comes from the session, and the role from `business_members`. Nothing else in a request is read for this. Each request asks the database again, so a removed member loses access with the next one.
- **One answer.** A business that doesn't exist, one of somebody else, a closed one and a missing permission all give the same 404. So does an opportunity of another area. Only a person who is signed out gets 401.
- **No copies.** The answers may not be stored by a browser or a proxy (`private, no-store`).

`GET /api/v1/me/businesses` lists the own businesses with role and permissions. A page can use it to show or hide a link. That is only for the eye and protects nothing.

## What keeps businesses apart in the database?
- One row for each person in a business, and only the three roles.
- An invented person fits only an invented business, and a real one only a real business. So demo sign-in can never open a real business.
- Private tables that come later carry the `business_id`, and refer to their parent with it. For example, a claim refers to an offer by its ID and its business together, so it can't belong to two.

## Row-level security: not yet
**Since then:** it was added with [ADR 22](0022-tenant-rows.md). This is why it had to wait.

PostgreSQL can also hide the rows of other businesses by itself. It would be a second line if a query forgets the business. It is not used now:

- **It would protect nothing today.** The app connects as the owner of the tables, and in the local setup as a superuser. For a superuser the rules never apply.
- **There is no private data yet.** Opportunities are about a whole area and are the same for each of its businesses. The only private table is the list of members, which has to be read before the business is known.
- **It has a price.** Each transaction must say which business it is for, also after a commit, and a mistake there gives empty pages or, with shared connections, the rows of somebody else.

[ADR 16](0016-offer-steps.md) decides it again for offers: after claims exist, as its own change. The first step is then a role for the app that owns no tables. Row-level security would be added to the check above, and never replace it.

## Opportunities
`GET /api/v1/businesses/<id>/opportunities` gives pages of at most 50, filtered by category and time. `/<opportunity id>` adds what it rests on. The names of the shops that were compared are shown, because the catalog is what anybody can see in a shop. What members of other shops do is not shown.

Numbers of people are rounded down to a multiple of the smallest group, and a smaller number is empty. A test compares all answers before and after a few people are added, and finds no difference.
