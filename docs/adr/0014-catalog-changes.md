# 14. Let owners change their catalog without losing changes

**Status:** Accepted, December 2026

## Problem
Owners and managers now say themselves what they offer, for how much and when. Several of them can work at the same time, connections fail in the middle of a request, and the numbers decide what counts as missing in a town. So no change may get lost, happen twice or appear from nowhere.

## Decision
- **One permission, `edit_catalog`,** for owners and managers. The check of [ADR 12](0012-business-access.md) runs first. After it, each query looks for an offer or location together with the business, so an ID of another business gives the same 404 as one that does not exist.
- **A version on what is edited.** Each offer has one, and the hours of each location have one. A change names the version that the person saw. If somebody else was faster, the answer is 409 and nothing is saved.
- **An ID on each new offer.** The browser makes it. If the answer gets lost and the same request comes again, it returns the first offer. The same ID with other values gives 409.
- **One lock for each business.** A change first locks the row of the business until its commit. So the number of offers, the version and the ID of a request are checked and saved without another change in between. A business that closes in that moment is refused too.
- **A record of each change,** in `business_changes`: who, when, what it was and what it is now. It is saved in the same transaction. The code only ever adds rows. The unique ID of a request is there too, so the database itself refuses a second one.
- **Each field has to be sent.** A forgotten price gives 400. Otherwise it would quietly become "not known".
- **Saving confirms.** The same values again only renew the date, because old information counts as not known.

## What was not chosen?
- **The last change wins.** It is simpler, but the first person never learns that their price is gone.
- **Only versions, without a lock.** This is enough for one offer. It does not hold the largest number of offers for a location when several are added at once.
- **`SERIALIZABLE` transactions.** They find the same conflicts, but each caller has to repeat a transaction that failed. A lock only waits.
- **A lock while somebody edits.** It would stay when a browser is closed.

## How do we know?
The tests send 8 requests at the same moment, each with its own database connection:

| At the same time | Result |
|---|---|
| The same new offer, 8 times | 1 offer and 1 record. All 8 get the same ID. |
| 8 changes of the same version | 1 is saved, 7 get 409 |
| 8 new offers with room for 3 | 3 are saved, 5 get 409 |

## Consequences
- Changes to one business happen one after another. A few people edit one business, so this costs nothing here.
- There is no way to merge two changes. The second person loads the page again.
- A change counts for gaps and scores with the next daily run.
- An owner can't add or move a location yet. `flask business add` does it, because finding a point for an address needs a service that allows its results to be kept.
- The record is not shown anywhere yet. The database does not stop somebody with full access from changing it.
