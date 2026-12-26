# 27. Deleting an account for good

**Status:** Accepted, December 2026.

## Problem
People can delete parts of their data, but not their account. Deleting one row is easy. The hard part is that nothing comes back later: from a request on its way, a worker that tries again, a replay of events, or a backup.

## Decision
**One transaction deletes the person.** It locks the businesses of the person and then the account, in the same order as changes of a team.

| Data | What happens |
| --- | --- |
| Account, usage counts, tips, saved places and lists, requests, consents, interest, messages, places in teams | Deleted, by the keys of the database |
| Demand events | Deleted with the person code, and their totals are counted again. No key links them to an account, so the code does it before the consents are gone |
| Places of offers that were kept or given back | Deleted. A kept place is free again |
| Places that were used | Stay, without the person, the code and the request. Otherwise the offer would give out one place too many |
| History of a business | Stays, without the account that did it, and without the number of a person who was added or removed |
| Search text that was shared, and counts for places | Stay. They never had a link to anybody |
| Chats | Deleted in Redis and in this process |

**Late work is refused by the database.** Each row about a person points at the account, and each event at its person code. The relay, the worker and the messenger may run again as often as they like. They only send IDs through Redis, and find nothing.

**A backup is cleaned again.** `account_deletions` has the number of each deleted account, when the account was made and when it was deleted. The same list is in Redis, which has its own disk. A backup of PostgreSQL from before brings the account back, but Redis still knows that it is deleted. `flask accounts delete-again` reads both and deletes the account like the first time. The web app also does this at its first request after a start, before it looks at who is signed in.

The time when the account was made is part of the list, because PostgreSQL gives the same numbers again after a restore. Without it, a new person could be deleted in place of an old one.

**The only owner of a business has to hand it over first.** Otherwise its offers would go on with nobody to answer for them.

## Alternatives
- **Mark the account as deleted.** The data would still be there, and each query would have to remember it.
- **One key for each person, and delete the key.** That also covers backups without a list. But every query that filters or counts would need the data in the clear, and there is one more service to run and to lose.
- **Wait 30 days before deleting.** Kinder after a mistake, but it means keeping what somebody asked us to delete. The second question has to be enough.

## What is not covered
- If PostgreSQL and Redis are both lost, the deletions since the newest backup are not known any more. The page about backups says how to keep the list with each backup.
- A backup has the data until the backup itself is deleted.
- A search that is answered at the very moment of the deletion can leave its chat in Redis. Nobody can open it, and it ends after two hours.
- Other web processes keep the places of a chat in memory for up to two hours, which nobody can open either.
- PostgreSQL overwrites deleted rows on the disk only when it cleans up the table.
- What was sent to Google or the AI provider follows their rules.
