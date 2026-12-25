# 5. Consent, person codes and minimum group sizes

**Status:** Accepted, December 2026

## Problem
Businesses should learn what a community wants without learning what any one person wants. In a small town, removing names is not enough.

## Decision
- **Separate consent.** Sharing demand is its own choice, off by default, with a version and dates. The older setting for sharing search text is never converted into it. A request can be saved without it, and then no event is created.
- **Fixed values only.** Events hold categories, price ranges, time windows and needs from fixed lists. They never hold search text, email addresses, exact locations or free text from AI.
- **A person code tied to the consent record.** It is made with a secret key. Withdrawing consent finds and deletes every event with that code, and a new consent gets a new code.
- **Codes that can be used are in a table.** Every event points to its code there. Withdrawing deletes the code, and the database deletes its events and outbox entries with it. It also refuses an event that arrives late, for example from the Go service, so nothing can be saved after the person stopped.
- **A new version when the meaning changes.** Version 1 covered requests and answers. Version 2 also covers finished searches, so everyone who agreed to version 1 must agree again before anything new counts. What they shared before moves to their new code, so one person is never counted as two, and turning sharing off still deletes all of it. Until they agree again, it stays until it is 30 days old.
- **A minimum group size,** set per community: 5 for synthetic communities and 11 for live ones. The server applies it, whatever the screen asks for.
- **Expiry.** Events are deleted before they are 30 days old, and totals after 180 days.
- **Provider content.** Results from Google Places are not stored or used to decide that a gap exists.

## Totals after their events are gone
Events are deleted a whole local day at a time. Then the day is closed: its totals are final, because there is nothing left to count. Totals under the minimum are deleted at that moment, and the others stay until they are 180 days old. Someone who stops sharing later is still inside an old number, but nothing connects the number to them. The privacy page says this.

## What the report shows
The totals leave the database only through one report, for people who may see the usage page. For one area and one finished day it lists every category, time window and signal. Each is either "not enough data" or a number rounded down to a multiple of the minimum, such as "11 or more".

| Someone tries to | What stops it |
|---|---|
| Read a small total | It looks exactly like zero. The report does not say which one it is. |
| Take a day from a week, or a part from its whole | The report has only separate totals of single days. A trend adds up only the rounded numbers of that report, so a week says nothing new. |
| Compare before and after one person leaves | Rounding hides it, except at a step. See below. |
| Watch a number grow during the day | Today is not shown. |
| Add many filters | There are only the area and the day. |

What is **not** protected:

- **A step.** If a total was exactly 22 and one person leaves, "22 or more" becomes "11 or more". Someone who looks at both moments learns that one person left, but not who. Random noise would prevent this and is not used, because small totals would then be wrong.
- **What someone already knows.** A person who knows 10 members of a group of 11 can guess something about the last one.
- **The database.** Small totals exist inside it while their events do. Only the report hides them.
- **The numbers about delivery.** They count events of all areas together, without category or area, and are exact.

If totals by week are added, they must replace the daily ones and not stand beside them.

## Consequences
- Within the 30 days, someone with full database access could link events that share a code. The code is not anonymous, and access must stay tight.
- A minimum group size does not prove that nobody can be identified. That is why the report is so limited, and tests check each limit.
- Totals of closed days can't be recalculated from events, so each total keeps the version of the rules that made it.
