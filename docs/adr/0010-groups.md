# 10. Keep groups of similar sentences with a fixed number

**Status:** Accepted, December 2026

## Problem
A category does not say what people talk about. Groups by meaning can, but the usual ways to make them start again each time, and group 3 of today is then not group 3 of tomorrow. Without a fixed number, nobody can say that a group grows.

## Decision
**The nearest center, not HDBSCAN.** Both were compared with the answer key of the invented towns, see [Grouping similar sentences](../evaluation.md#grouping-similar-sentences). HDBSCAN was not clearly better, needs a large library, and would need a second step to find the same groups again.

**A sentence is placed once.** `flask needs group` takes the sentences that are in no group yet, the oldest first. Each joins the closest group of the same area, category and needs, or starts a new one. Nothing else moves, so the ID of a group in `need_groups` is its number.

**The center is not saved.** Each run makes it again from the vectors of the sentences that are left. So a deleted sentence has no influence any more. A group without sentences is deleted, and its number is not used again.

**Another method starts again.** The name of the method holds the versions of the grouping, the reader and the model. If one changes, all groups are made new, with new numbers. Old and new groups are not the same thing, and a silent match would hide that.

**A name from its own words.** A group is called by its category, its needs and up to three words that most of its people use, without prices, times and what they do not want. No paid model is asked.

## Privacy
- Only invented areas have sentences, so only they can have groups. The database refuses a group for a real area.
- A word is in a name only if at least as many different people use it as the smallest group of the area (5). So it is never the word of one person.
- The number of people is saved only rounded down to a multiple of 5. A smaller group has the number 0 and no words, and `list_groups` leaves it out.
- After a deletion, the number and the words stay until the next run.

## Groups are a detail
The decisions about gaps don't read them, and a test checks that. The groups are too rough for more: about one sentence in five of a group is about something else.

## Consequences
- Over many weeks a group can move away from what it was at first, because its center follows the newer sentences. Nothing corrects that yet, and the comparison covers only four weeks.
- Two groups that turn out to be about the same thing are not joined.
- Nothing runs the command by itself, and nothing shows the groups yet.
