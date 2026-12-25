# 11. Rank what is missing with a simple formula

**Status:** Accepted, December 2026. The formula was written down here before anything was scored with it.

## Problem
A list of gaps does not say which one matters most. A model could learn that from offers that worked, but there are none yet. So the order has to come from rules that everyone can read and check.

## What is an opportunity?
A decision about a need ([ADR 8](0008-gaps.md)) becomes an opportunity in two cases:

- `likely_gap`: every offer that the catalog knows does not fit.
- `said_no`: the catalog doesn't know enough, but most people found nothing. This is always marked as less sure.

A need that is covered on some of the days or farther away is not an opportunity yet.

## Score, version 1
Three parts, each from 0 to 100, are saved and shown apart:

| Part | Weight | What it is |
|---|---|---|
| Demand | 35 | 3 points for each person who asked and 1 for each who searched, in the last four weeks. The scale is a logarithm: 100 is reached at 300 points, and ten more people matter less if there are many already. |
| Unmet | 30 | The share of people who answered "not found" |
| Trend | 10 | 50 if demand is steady. A clear change moves it by half of its percent. It is the trend of the whole category in the area. |

`score = sum of weight × part / sum of weights`

- **A part that is not known is left out**, and the others share its weight. It does not count as 0.
- **The weights are set by hand.** Nothing was learned, because there are no results to learn from. They follow the first design, without its two other parts: confirmed interest doesn't exist before the waiting lists, and the quality of the catalog belongs to how sure we are.
- **Likely gaps come first**, then what people say no to. The score orders each of the two.
- **It is not a forecast of customers or money**, and 80 is not "twice as good" as 40.
- **Sentences don't count.** They can be read wrong, and only invented areas have them.

A person who searches and asks counts for both. Only rounded numbers are saved, so the two can't be compared. For the same reason a few people who found something can count as none, and then the unmet share is a little too high.

## How sure we are
This is apart from the score, or a large need with few data would look like a small one. The doubts are saved by name:

| Doubt | When |
|---|---|
| `supply_not_known` | Some offers could fit, but their data is missing or old |
| `few_offers` | Fewer than 3 offers have clear answers |
| `aging_data` | Data of an offer is older than half of the 90 days for which it counts |
| `days_matter` | Something fits on the other days. The day of asking stands for the day that is wanted, and that is a guess. |
| `few_answers` | Too few people said if they found something |

`high` means a likely gap without doubts, `medium` with one. Everything else is `low`. `high` does not mean certain: a shop that the catalog doesn't know is never seen.

## Privacy
The score is made only from numbers of people that are rounded down already, and from trends that add up only published totals. So it can't tell anything new about a small group.

## Consequences
- `flask opportunities find` scores the newest decisions again. A second run replaces the first.
- An opportunity is deleted together with its decision. So after `flask gaps find` this has to run again.
- The rows are made again each day, but the same need in the same area keeps its `need_id`, so a link to it goes on working.
- Another formula gets another version. Old rows keep theirs.
- Nothing shows the opportunities to people yet.
