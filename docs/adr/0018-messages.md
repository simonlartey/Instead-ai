# 18. Tell people about offers, once

**Status:** Accepted, December 2026

## Problem
People who asked for something should hear when there is an offer for it. A town can have many of them, so the click of the owner can't wait for all. Workers stop at bad moments, answers get lost, and somebody can turn messages off while they are being made.

## Decision
- **A job in PostgreSQL.** The step of an offer and its job are saved in one transaction (an outbox). So there is a job exactly if the step happened. There are three: people are asked, the business hears that enough want it, and people hear that it is published.
- **No Redis here.** The blueprint sends these through Redis Streams. That path carries demand events without a person, and a message needs one. Keeping them apart is worth more than one shared path. There are only a few jobs for each offer, so a table with `FOR UPDATE SKIP LOCKED` is enough.
- **All messages of a job are one transaction,** together with the note that the job is done. A worker that stops in the middle leaves nothing behind.
- **One row for each person, offer and kind,** as a rule of the database. Even a job that is done again by hand tells nobody twice.
- **A message points at the agreement of the person.** Turning messages off deletes the agreement, and the database deletes the messages with it. If a job makes a message at the same moment, the database refuses it, and the job starts again without this person. The worker does not have to be careful.
- **A business is told without an agreement** that enough people want its offer. It set the goal itself. Only owners and managers hear it, and only while they are.
- **Only what is still true is made and shown.** If an offer was cancelled before the job was done, nobody is told. A message about an offer that ended is not shown any more.
- **Its own worker with its own database role.** The worker that counts demand must never learn who a person is. This one has to know whom to tell, but reads no names, no email addresses and no demand events.
- **No text is saved.** A message holds its kind, and the app makes the words from the offer.

## If something fails
A failed job is tried 5 times, after 2, 4, 8 and 16 seconds. Then it stays on the list with the name of the error until somebody runs `flask messages retry`. If the database can't be reached, no try is counted, and the worker waits up to 30 seconds.

## How do we know?
| What happens | Result |
|---|---|
| 4 workers and 1 job for 12 people | 12 messages |
| The worker stops after making the messages and before the commit | 0 messages. The next one makes all 12. |
| The same job is done again | Still 12 |
| Somebody turns messages off while their message is being made | None for them, and 11 for the others |
| Somebody turns messages off after they got some | Their messages are gone |

## Consequences
- An offer for very many people is one long transaction. For a town that is fine. For a city, a job would have to be split.
- Somebody who asks for the same thing later gets no message about an older offer, but sees it in the list.
- Turning messages off also deletes those already read.
- One more container. The app works without it, and the jobs wait.
