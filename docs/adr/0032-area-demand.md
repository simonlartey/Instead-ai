# 32. Show local demand and offer results without new numbers

**Status:** Accepted, December 2026

## Problem
The portal had a list of unmet needs, and one page for the results of each offer. It could not answer simpler questions without opening many pages: which categories grow, which of them the known shops cover already, and which offer worked best.

## Decision
- `GET /api/v1/businesses/<id>/demand` returns the last 12 whole weeks of each category in the area, the trend, and how the known offers cover its needs on weekdays and weekends. It needs the same permission as the list of needs.
- `GET /api/v1/businesses/<id>/offers` now has `people` for each published offer: who was told, claimed a place and came.

There is no endpoint for the first page alone. It puts together the needs, the demand, the offers and the catalog, which the other pages load too. So each number has one source.

| Number | Made from |
|---|---|
| Weeks and trend | The weekly numbers, with the same rule as on the page of a need ([ADR 5](0005-consent-and-privacy.md)) |
| `covers` | The saved decisions of the newest day ([ADR 8](0008-gaps.md)), also about needs that are covered |
| `people` | As on the page of the results ([ADR 21](0021-results.md)) |

## Privacy
**The new answers may not say more than the old ones.**

- A week with too few signs is empty, and not zero. A category that was too small in each week is missing, just as if nobody had asked.
- A need counts only if at least the smallest group asked for it. That holds for covered needs too, which no page showed before.
- "Told" stays rounded for each offer. The portal does not add it up, because the same person can be told about several.

The requests run with the database role that sees one business only ([ADR 22](0022-tenant-rows.md)). Tests compare the numbers with the pages that they come from.

## What is left out, and why?
- **Money and forecasts.** Nobody pays in Instead, and no forecast was better than last week's number.
- **A rate of "claimed out of told".** People find offers without a message too, so it would not be a share of anything.
- **Claims by day.** The exact day of a visit says more about a person than the business needs.
- **A total of all categories.** One person can be in several.

## Consequences
- The first page makes four requests at once instead of one. Each answer is also what another page needs, so changing pages waits for nothing.
- The people of all offers take two queries, however many offers there are.
