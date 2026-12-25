# 16. Take an offer through fixed steps

**Status:** Accepted, December 2026

## Problem
A business can answer an opportunity with an offer for a limited time and number of people. People will plan around it. So it must not change under them, be published twice, or appear without being checked. Several people of a business can click at the same time, and answers get lost.

## The steps
| From | Action | To | Who |
|---|---|---|---|
| Draft | `submit` | In review (real), or as after `approve` (invented) | Owner, manager |
| In review | `take_back` | Draft | Owner, manager |
| In review | `approve` | Collecting interest, or ready if there is no goal | Admin |
| In review | `send_back`, with a note | Draft | Admin |
| Collecting | Nobody. It happens when enough people want it ([ADR 17](0017-interest.md)) | Ready | |
| Ready | `publish` | Published | Owner, manager |
| Published | `end` | Ended | Owner, manager |
| Draft, in review, collecting, ready | `cancel` | Cancelled | Owner, manager |

`app/offers/steps.py` is the only place that says it. What is not listed is refused with 409. Nothing is ever published without a click by the business.

## Decision
- **Only a draft can change.** What an admin approved, and what people said yes to, stays the same. For another text there is a new offer.
- **A published offer can be ended, not cancelled.** Then nobody new can claim it, but people who did keep their place.
- **Each step names the version that was seen.** If the offer is newer, the answer is 409. If exactly this step was done from that version already, the answer is the offer and nothing happens again. This helps after a lost answer.
- **Locks in one order:** the business, then the offer. A claim will lock the offer too, so an offer can't end in the middle of one.
- **Time counts by itself.** An offer runs until midnight in its area. Whoever reads it compares the time, so it is over even if no job has written that down.
- **A copy of the need.** Opportunities are made again each day, so an offer keeps what people asked for on the day it was written.
- **The database checks too:** a real offer can't pass the review without a time of review, a published one has an end, and a goal is never smaller than the smallest group (11 real people, 5 invented ones). A smaller goal would show how few people there are.
- **Each change is recorded** in `business_changes`, in the same transaction.

## Row-level security: later, in its own change
**Since then:** it was added with [ADR 22](0022-tenant-rows.md), without a second sign-in for the app.

[ADR 12](0012-business-access.md) asked for this decision with the first private tables. The answer is yes, but not yet:

- The rules depend on who reads. Members see their drafts, people see what is published, an admin sees what waits, and a worker sees claims. Written now, they would be written again with each of the next parts.
- It needs a role for the app that owns no tables. This changes the setup of every installation, so it should happen once.

Until then, an offer is only ever looked up together with its business, and one test tries every route with the owner of another one. The database already keeps an offer, its business and its location together. Claims will refer to the offer and the business as a pair.

## How do we know?
All 49 pairs of state and action are tested. At the same moment, each with its own database connection:

| At the same time | Result |
|---|---|
| 8 times `publish` | Published once, with one end. All 8 get the same offer. |
| 4 times `publish` and 4 times `cancel` | One of the two happens once. 4 requests get 409. |
| The same new draft, 8 times | 1 draft |

## Consequences
- The state in the table can say "published" after the end. Code has to ask `state_at(now)`.
- An offer that is ready waits until somebody publishes or cancels it. The requests of the people who asked for it end after 30 days, so waiting too long means that fewer can be told.
- An admin who also works for a business could approve its offers. The record shows who did it.
