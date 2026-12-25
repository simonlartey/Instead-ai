# 19. Claim a place of an offer

**Status:** Accepted, December 2026

## Problem
A business prepares for a fixed number of people. If 100 people click at once and there are 10 places, exactly 10 may get one. A place that nobody uses must come back, and a lost answer or a second click must not cost another place.

## Decision
- **A claim is a row with a state:** held, and then redeemed, cancelled or expired. The last three are final.
- **Each change locks the offer first, and then counts.** Two people can't both see the last place, because the second one waits until the first is saved. The time is read after the wait, so nobody gets in after the end of the offer.
- **Places are counted, not kept in a number.** A counter would be faster, but it can go wrong: each way to free a place has to remember to change it. An offer has up to 1,000 places, so counting its rows is quick.
- **A place is held for 48 hours,** or until the offer ends if that is sooner. Whoever counts looks at the time, so a place is free in the moment it runs out. No job has to run for it.
- **Safe to send again.** The browser makes a `request_id`. The same one returns the first claim, also if it was cancelled since. So a request that arrives late never takes a place again. Another request returns the place that the person already has.
- **The database has the last word.** An index allows one held or redeemed claim for each person and offer. Foreign keys keep the business of the claim the same as that of the offer, and real people away from invented offers.
- **Who may claim:** the same people who see the offer, because they asked for it or said they would want it. The people of the business can't. For everybody else it does not exist (404).
- **Three times at most.** Otherwise somebody could keep a place for weeks by claiming it again.
- **Ending an offer early stops new claims only.** Who has a place keeps it until its time is over.
- **The business sees the exact number of places taken.** Interest is rounded, but this number is needed to prepare. It never sees names. People see only if an offer is full, not how many places are left.

## Why not another way?
| Instead | Why not |
|---|---|
| `SERIALIZABLE` transactions | They would also be correct, but most of the 100 would fail and have to be tried again. |
| A counter in Redis | Two systems would have to agree. After a crash between them the number would be wrong. |
| A queue | People would wait to hear if they got a place. |

The price is that claims of one offer happen one after the other. Different offers don't wait for each other.

## How do we know?
Tests with a real PostgreSQL. Each request has its own connection. The pool has up to 15 of them, so of 100 requests up to 15 meet in the database and the others wait for a connection.

| At the same time | Result |
|---|---|
| 100 people claim 10 places | 10 get one, 90 are told that it is full |
| One person claims 8 times | One place, and 8 times the same answer |
| 12 people claim 2 places that just ran out, with the two who had them | 2 get one |
| 3 give their place back while 9 others claim | Never more than 3 |
| The business ends the offer while 5 claim | Whoever is after the end gets 404 |

## What is not protected
- **Several accounts.** Somebody with two accounts can get two places.
- **Not coming.** A place is held for up to 48 hours for somebody who never comes. Nothing happens to them.
- **A deleted account** takes its claims with it, also the used ones. The place is then free again.

## Consequences
- Claims are deleted after 180 days.
- There is no waiting list. When a place is given back, whoever looks next can have it.
