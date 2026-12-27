# API

The primary search blueprint is exposed under `/api/v1`. Search, discovery and place-photo endpoints require a signed-in session and return `401` without one. They are rate limited per user and return `429` when a limit is reached.

## Start a search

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

## Retrieve a search session

```http
GET /api/v1/search/{session_id}
```

## Continue a search conversation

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

## Discovery endpoint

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

## Place-photo proxy

```http
GET /api/v1/place-photo
```

This endpoint retrieves configured place photos without exposing provider implementation details directly in the frontend.

## Lists of saved places

A person can have up to 20 lists, and a saved place can be in several. Every response holds all lists of the signed-in user, as `{"lists": [{"id": 1, "name": "Date night", "place_ids": ["..."]}]}`.

- `GET /api/v1/saved-lists` returns the lists by name.
- `POST /api/v1/saved-lists` makes a list from `{"name": "..."}` and also returns its `created_id`.
- `PATCH /api/v1/saved-lists/<id>` renames a list.
- `DELETE /api/v1/saved-lists/<id>` deletes a list. Its places stay saved.
- `POST /api/v1/saved-lists/<id>/places` adds saved places, and `/places/remove` takes them out, as `{"place_ids": ["..."]}`.

The database itself keeps a list to places that its owner saved. Removing a saved place takes it out of every list.

## Saved places

Saved places belong to the signed-in account, up to 100 per person. Only the Google place ID and the time it was saved are stored. IDs are sent in the request body as `{"place_ids": ["..."]}`.

- `GET /api/v1/saved-places` returns the saved IDs, newest first.
- `POST /api/v1/saved-places` saves places. Repeating a request is safe.
- `POST /api/v1/saved-places/remove` removes places.
- `POST /api/v1/saved-places/details` looks up at most 25 saved places. Places that cannot be loaded are listed under `unavailable`. With the Google provider, each place is one paid request. A place comes with at most one photo reference, which the dashboard loads through the place-photo proxy.

## Demand requests

A signed-in person can ask for something that is hard to find near them. Every choice comes from a fixed list, so nobody can write a name, an address or anything else about a person.

- `GET /api/v1/communities` returns the areas where the person can ask. The page picks the one around the chosen location, so the location itself is not sent.
- `POST /api/v1/needs` saves a request. Asking again for the same thing returns the open request.
- `GET /api/v1/me/needs` returns the person's requests, and `POST /api/v1/me/needs/<id>/cancel` cancels one.
- `POST /api/v1/search-feedback` takes a search's `session_id`, a `community_id` and `found` as `true` or `false`. It returns choices that suit a request.
- `GET` and `PUT /api/v1/me/consents` show and change `demand_sharing`, which is off by default and separate from sharing search text.

With demand sharing on, a request, an answer or a finished search also saves a demand event. For a search, only what matches the fixed lists is saved, never the words. The event has fixed choices, an area and a time. A code made with `DEMAND_CODE_KEY` stands for the person, so that one person counts once. The fake assistant names no category, so with it every search counts as “other”. Turning sharing off deletes those events, and so does cancelling a request. Events are deleted within 30 days, and requests after 180. [ADR 5](adr/0005-consent-and-privacy.md) explains the choices, and [ADR 3](adr/0003-outbox-and-redis-streams.md) explains how each event becomes part of a total.

An area for real people is added with a command. Totals about fewer people than its smallest group, 11 or more, are never shown:

```bash
python -m flask --app run.py community add "Waterville, ME" --latitude 44.552 --longitude -69.6317 --radius-km 15
```

`demo seed` adds an area for the invented people. Real and invented areas are never mixed, and a database marked as a demo refuses real ones.

Accounts in `USAGE_VIEWER_EMAILS` can see the totals. Everyone else gets 404:

- `GET /api/v1/admin/demand` returns one area on one finished day, chosen with `community_id` and `day`. Requests, "not found" answers and finished searches are separate. A total under the smallest group is `not_enough_data`, like zero, and others are rounded down.
- `GET /api/v1/admin/jobs` returns how many events wait, were sent, were handled and failed, and the age of the oldest unfinished one.
- `/admin/demand` shows both. To see it with invented numbers in development, run `python -m flask --app run.py demo demand` while the worker runs.

## Catalog

The catalog holds what local businesses offer: a category, a price, needs, opening hours and where. Owners change it in the business API below, and the app compares it with demand. [ADR 7](adr/0007-catalog.md) explains the choices.

- It holds only invented data and what owners enter themselves. **Nothing from Google may be saved in it.**
- What is missing or older than `CATALOG_FRESH_DAYS` is "not known", and never "no". A real area starts with an empty catalog, which says nothing about what exists there.
- `demo seed` adds a few invented businesses, with gaps on purpose.

See how much is known in each area. This only reads:

```bash
python -m flask --app run.py catalog check
```

## Businesses

Owners, managers and staff of a business sign in like everybody else. What each may do is checked with every request, from the session and the database. [ADR 12](adr/0012-business-access.md) explains it. Behind that check, PostgreSQL hides the private rows of all other businesses ([ADR 22](adr/0022-tenant-rows.md)).

A person can ask to become the owner of a business, or to add a new one. An admin (`ADMIN_EMAILS`) checks that they can be reached there before approving. [ADR 30](adr/0030-business-requests.md) explains how, and what the check can’t show.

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
- `PUT /api/v1/me/workspace` with a `business_id`, or `null` for the personal workspace, remembers where the person is. Sign-in leads there. [ADR 31](adr/0031-workspaces.md) explains who starts where.
- `GET /api/v1/businesses/<id>/opportunities` returns what is missing in the area, for owners and managers. Choose with `category` and `time_window`, and page with `limit` (at most 50) and `cursor`.
- `GET /api/v1/businesses/<id>/opportunities/<opportunity id>` adds the offers that were compared, the weeks and related groups.
- `GET /api/v1/businesses/<id>/demand` returns the weekly demand of each category in the area, and how well the known offers cover it on weekdays and weekends. [ADR 32](adr/0032-area-demand.md) says what each number means.
- `GET /api/v1/businesses/<id>/catalog` returns the own locations with hours and offers.
- `POST .../catalog/offers`, and `PUT` or `DELETE .../catalog/offers/<offer id>`, change the offers. `PUT .../catalog/locations/<location id>/hours` replaces the hours of a week and of special days. [ADR 14](adr/0014-catalog-changes.md) explains versions and repeated requests.
- `GET` and `POST .../members`, and `PUT` or `DELETE .../members/<user id>`, manage the team, for owners only. [ADR 15](adr/0015-business-team.md) explains why an owner always stays.
- `GET` and `POST .../offers`, `PUT .../offers/<offer id>` and `POST .../offers/<offer id>/actions` write an offer for an opportunity and take it from a draft to its end. An admin reads the offers of real businesses first, at `/api/v1/admin/offers`. [ADR 16](adr/0016-offer-steps.md) explains the steps.
- `GET /api/v1/me/offers` lists the offers for something that the signed-in person asked for, and `PUT` or `DELETE .../<offer id>/interest` says "I would want this" or takes it back. `GET` and `PUT /api/v1/me/messages/agreement` turn messages about offers on or off, which is off at first. [ADR 17](adr/0017-interest.md) explains both.
- `POST /api/v1/me/offers/<offer id>/claims` keeps one place of a published offer for 48 hours, and `POST /api/v1/me/claims/<claim id>/cancel` gives it back. Sending the same `request_id` again is safe. [ADR 19](adr/0019-claims.md) explains why there are never too many.
- `POST /api/v1/me/claims/<claim id>/code` shows a new code for a place, and `POST /api/v1/businesses/<id>/redemptions` lets the people of that business take it once. [ADR 20](adr/0020-redemption.md) explains the code.
- `GET /api/v1/businesses/<id>/offers/<offer id>/results` shows how many people were told, claimed a place and came, and the need before and after. [ADR 21](adr/0021-results.md) says what these numbers can’t show.
- `GET /api/v1/me/messages` lists what the person was told about offers, and `POST .../messages/read` marks it as read up to one message. [ADR 18](adr/0018-messages.md) explains how nobody is told twice, or after they stopped.

Messages are made by their own worker. Without it, jobs wait in PostgreSQL. Give it its database role once, and start it:

```bash
MESSENGER_DATABASE_PASSWORD=local-only python -m flask --app run.py messages set-up-role
docker compose -f infra/compose.yaml up --build --detach --wait messenger
```

`python -m flask --app run.py messages retry` tries jobs again that failed five times.

The page at `/business` opens with an overview of the gaps, the demand and the own offers. "Market" compares each gap with the business, and owners and managers change what they sell and their opening hours under "Catalog". They write, publish and end offers for a limited time under "Offers", starting from a gap. An offer of a real business first waits for an admin (`ADMIN_EMAILS`) at `/admin/offers`. Owners add and remove people under "Team". It has to be built once, see [portal/README.md](../portal/README.md).

Everyone else gets the same 404 as for a business that doesn't exist. Numbers of people are rounded down, and `null` if they are too small.

## Usage counts

Instead counts activity per account per day, without search text or place IDs. Place actions are also counted per place per week, without an account. Search text is saved only for users who turn on sharing, and is stored without an account, session, location or exact date.

- Search text is deleted within 30 days and counts after one year. The daily worker deletes them, and so does the first request of each day.
- `POST /api/v1/usage/place-actions` counts an action on a place.
- `PUT /api/v1/usage/search-text-sharing` turns sharing on or off.
- `/admin/usage` shows the totals to accounts in `USAGE_VIEWER_EMAILS`.

## Deleting an account

`DELETE /api/v1/account` deletes the signed-in account with everything about the person, in one transaction, and signs out. The profile menu has it under “Delete my account”. The only owner of a business has to make somebody else an owner first. [ADR 27](adr/0027-delete-account.md) says what is kept.

After restoring a backup, delete the accounts again that came back with it. The first request to the app does it too:

```bash
python -m flask --app run.py accounts delete-again
```

## Student deals

The project includes API modules for student-deal submission and moderation. Refer to:

```text
app/routes/api/deals.py
app/routes/api/deal_moderation.py
```

for the currently registered request paths, authorization requirements, and response schemas.
