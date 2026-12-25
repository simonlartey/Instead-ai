# 17. Ask people before an offer is published

**Status:** Accepted, December 2026

## Problem
A business should know if people would want its offer before it buys ingredients or adds a shift. But a "yes" says something about a person, and in a small town a small number can point at somebody.

## Decision
- **Only people who asked for it are asked.** Somebody sees an offer that collects interest if they have an open request for the same category in the same area, their time and budget fit, and what they need is part of the need that the offer is for. For everybody else the offer does not exist (404).
- **A yes binds nobody.** It is no claim, and nothing is reserved.
- **One row for each person and offer,** as the primary key. A repeated yes changes nothing. It can be taken back at any time, also after the request has ended or the offer is over, and then the row is gone.
- **The last yes that is needed makes the offer ready,** in the same transaction, while the offer is locked. Nobody has to run a job. The record of changes says that the goal was reached, without a name.
- **Ready stays ready.** If people take their yes back later, the number goes down, and the business sees that before it decides to publish. An offer that moves back and forth would be harder to understand and could be published in the wrong moment.
- **The people of a business can't say yes to its offers.** They could fill up the goal, and would know more about the others who said yes.
- **The business sees rounded numbers:** a multiple of the smallest group (11 real people, 5 invented ones), and "fewer than 11" below it, also if it is zero. It never sees who.
- **Beside the score, not in it.** The formula of the score was tested on stories that are used up, so a changed one could not be checked.
- **Messages need their own agreement,** off at first. Sharing demand is about what we count, and messages are about what we send. One is never read as the other. Turning messages off deletes the row, and a new version of the text counts only after people agree again.

## Locks
A yes locks only the offer, never the person or the business. A change by a business locks the business and then the offer, and writes a row that points at the person who did it. If a yes locked the person first, the two could wait for each other forever.

## How do we know?
Each request has its own database connection:

| At the same time | Result |
|---|---|
| 12 people say yes, and the goal is 10 | All 12 count. The offer gets ready once, with one row in the record. |
| One person says yes 8 times | Counted once |
| 5 take their yes back while 4 others say yes | Exactly 4 are left |
| The last yes that is needed, while the business cancels | One of the two happens. If the yes was first, the business gets 409 and sees that the offer is ready. |

## What is not protected
- **Watching the number.** Somebody who looks often sees when it crosses 11 or 22. They learn that one more person said yes at that time, but not who.
- **The goal.** When an offer is ready, the business knows that exactly this many people had said yes. So a goal can't be smaller than the smallest group.
- **The database.** It knows who said yes, because a message has to reach them. The rows are deleted after 180 days, or with the offer or the account.

## Consequences
- Requests end after 30 days. If nobody new asks, an old offer runs out of people who can say yes.
- What people need has to be named in the need of the offer. Somebody who asked for vegetarian food is not asked about an offer for "any food", even if the business would have something vegetarian.
