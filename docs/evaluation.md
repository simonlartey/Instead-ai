# How the system is tested with invented data

`simulation/` makes two invented towns, Quillbrook and Fennimoor, with shops, people and demand. We decide what is missing in each town and write it down separately. Later parts look for gaps in the towns, and are scored against these answers.

## What this can and can't show

**It can show** that the rules do what we meant: that a gap is found, that enough supply is not called a gap, that missing data is called "not known", and that a change made something better or worse.

**It can't show** that any of this is right for a real town. We wrote the demand, the shops and the answers ourselves, with our own idea of what a gap is. Real people want more things and do not follow a plan. A good score here is not proof of real demand, and not a promise for a business.

Other limits:

- The fixed categories can't say "international". In that story, the only grocers in town are import grocers, so the shops still show the right answer. Next to an ordinary supermarket, the category and the price alone would not show this gap.
- The answers about shops follow one written rule, below. A later part that uses the same rule will agree with it more easily than a person would.

## Making the towns

```bash
python -m simulation make --profile demo --seed 1
```

| Profile | Events | People | Shops |
|---|---|---|---|
| `tiny`, for every test run | 407 | 64 | 22 |
| `demo` | 12,278 | 1,325 | 88 |
| `bench` | 102,237 | 11,099 | 220 |

These are for seed 1. Even `bench` takes only seconds. The same seed, profile and version give the same files, byte for byte. This was compared on macOS and Linux, both with Intel processors. A manifest holds the seed, the profile, the version, the counts and a checksum, and a test compares the checksum of `tiny`.

## The stories

Each story is in one split only: `tuning` for setting rules, `choosing` for picking a method, and `final` for the last score.

| Story | Split | What is true |
|---|---|---|
| Late meals | tuning | Quillbrook: a gap, with more demand on Friday and Saturday. Kitchens close at 10 PM, and the late one costs too much. Fennimoor: no gap, because a cheap one never closes. |
| Enough | tuning | Many people want coffee, a quiet place to study or a gym, and all of it exists. |
| Pattern in time | tuning | Films: no gap. More on weekends, a season, two days without data and one day with a spike. |
| Groceries | choosing | Import groceries: partly, because the affordable shop is 9 km away. Evening groceries: no gap. Delivery: a gap. |
| Sparse | choosing | Nails: not known, because the data is old or missing. Rides: not known, because the catalog has none. Climbing: a gap, but only 3 people want it, so it must never be shown. |
| Repairs | final | Weekdays: no gap. Weekends: a gap in Quillbrook. In Fennimoor, Saturday is covered and Sunday is not. |
| Messy delivery | final | Evening supplies: a gap. Events come late, twice and in the wrong order, one person repeats a search many times, and some people stop sharing. |

### When is something a gap?

An offer fits if everything about it is known and right: the category, the price, each need, and the opening hours on each day that people want it.

- **No gap:** an offer within 5 km fits.
- **Partial:** one fits, but only on some of the days or farther away.
- **Gap:** none fits, and that is known.
- **Unknown:** none fits for sure, and something is missing or old. An empty catalog is also unknown.

**Importance** is the number of different people in the last three weeks, times the part of the need that is not covered.

## The answers stay apart

- Towns go into `world/`, and answers into `answers/`. Only `evaluation/answers.py` reads the answers, and nothing in `app/` uses `simulation/` or `evaluation/`.
- Tests check that no file of a town names a story, a split or an answer, that IDs and order do not group the stories, and that other names for stories and answers give the same town.
