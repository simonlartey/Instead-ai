# 21. Show what came of an offer, without saying why

**Status:** Accepted, December 2026

## Problem
A business wants to know if its offer helped. It is easy to show a number that looks like proof and is none: fewer people may miss late food because the holidays started.

## Decision
**Two parts, kept apart:** what people did with the offer, and how the need was before and after it.

| Number | How it is counted | Shown |
|---|---|---|
| Told | People who got the message that the offer is published, and still have messages on | Rounded down to a multiple of the smallest group |
| Claimed | Different people who ever claimed a place | Exact |
| Came | Codes that were taken at the counter | Exact |

- **Told is rounded, and the others are not.** Being told follows from what somebody asked for, which is private. Who claims a place decided to come to the business, which has to prepare for them.
- **No rate of "claimed out of told".** People find the offer without a message too, so the second number is not a part of the first. "6 of the 9 came" is fine.
- **The need comes from the saved decisions** ([ADR 8](0008-gaps.md)), for exactly the need that the offer was made for. Each decision is about four weeks. Before is the last one that ends before the offer started, and after is the first one that starts after it. The day of the start belongs to neither.
- **Nothing is shown too early.** Until four whole weeks are over, the page says when to look again.
- **A missing day is not zero.** If no decision was made close to that day, the page says that nothing was counted. If there were decisions but none about this need, it says "fewer than 5" or 11.
- **No word about the cause.** There is no arrow, no percent and no "your offer worked". The page says that it is no proof.

## Why no better test?
To know the cause, some people who asked would have to be kept from seeing the offer, by chance. In a small town the groups would be too small to show anything, and it would be unfair to those who miss out. It could be tried with invented people, who would only do what we told them to.

## How do we know?
Tests with invented stories, where the right answer was written down first: people who miss it less, no change, a need that got worse, and one that nearly went away. The page has to show each of them, also the bad ones. Others check that another business and the staff get the same answer as for an offer that does not exist.

These stories test that we count correctly. They say nothing about real offers.

## Consequences
- The numbers of people go away with the claims and messages after 180 days, and the need with its decisions.
- If somebody turns messages off, "told" can get smaller later.
- Decisions have to be made each day (`flask daily`), or there is nothing to compare.
