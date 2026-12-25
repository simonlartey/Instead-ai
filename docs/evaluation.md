# How the system is tested with invented data

`simulation/` makes two invented towns, Quillbrook and Fennimoor, with shops, people and demand. We decide what is missing in each town and write it down separately. Later parts look for gaps in the towns, and are scored against these answers.

## What this can and can't show

**It can show** that the rules do what we meant: that a gap is found, that enough supply is not called a gap, that missing data is called "not known", and that a change made something better or worse.

**It can't show** that any of this is right for a real town. We wrote the demand, the shops and the answers ourselves, with our own idea of what a gap is. Real people write in more ways, want more things and do not follow a plan. A good score here is not proof of real demand, and not a promise for a business.

Other limits:

- All sentences come from one source. The final ones were written separately and last, with other subjects and other words for prices and times, but not by anyone else.
- Most sentences are filled-in templates. The `demo` towns have 4,371 sentences, but only about 770 different ones, and that includes typing mistakes.
- The fixed categories can't say "international". In that story, the only grocers in town are import grocers, so the shops still show the right answer. Next to an ordinary supermarket, the category and the price alone would not show this gap.
- The answers about shops follow one written rule, below. A later part that uses the same rule will agree with it more easily than a person would.

## Making the towns

```bash
python -m simulation make --profile demo --seed 1
```

| Profile | Events | People | Shops | Sentences |
|---|---|---|---|---|
| `tiny`, for every test run | 456 | 73 | 22 | 177 |
| `demo` | 13,000 | 1,498 | 88 | 4,371 |
| `bench` | 104,049 | 11,685 | 220 | 32,441 |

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
| Noise | each has its own | Sentences about many things: typing mistakes, repeats, sentences that ask for nothing, and "not", as in "not pizza". |

### When is something a gap?

An offer fits if everything about it is known and right: the category, the price, each need, and the opening hours on each day that people want it.

- **No gap:** an offer within 5 km fits.
- **Partial:** one fits, but only on some of the days or farther away.
- **Gap:** none fits, and that is known.
- **Unknown:** none fits for sure, and something is missing or old. An empty catalog is also unknown.

A test loads the towns and checks each answer against the catalog with this rule.

**Importance** is the number of different people in the last three weeks, times the part of the need that is not covered.

## The answers stay apart

- Towns go into `world/`, and answers into `answers/`. Only `evaluation/answers.py` reads the answers, and nothing in `app/` uses `simulation/` or `evaluation/`.
- About a third of the events come with a sentence. Such an event has the category "other" and nothing else, because reading the sentence is the task.
- Tests check that no file of a town names a story, a split or an answer, that IDs and order do not group the stories, and that other names for stories and answers give the same town.

## The splits

There are 157 hand-written sentences and 71 templates. Two sentences are compared by the share of three-letter pieces that both have: 1 means the same, and 0 means nothing in common. The closest pairs from different splits are:

| Similarity | One | Other |
|---|---|---|
| 0.38 | gym with a student discount (tuning) | yoga with a student price (choosing) |
| 0.32 | yoga that isn't heated (choosing) | belt that isn't leather (final) |
| 0.32 | cinema tickets for under $12 (tuning) | copy a key for $12 or under (choosing) |

A test fails at 0.45. `python -m simulation similar` shows more. This compares letters and not meaning, and each split has sentences about every category.

## Reading a sentence

`app/needs` reads the category, the highest price, the time, the days, the needs and what is left out. It can also answer "asks for nothing" or "not sure". It gets only the text, and never an answer.

```bash
python -m evaluation.reading --split choosing
```

How it is scored:

- Each different sentence counts once, however often the towns use it. A template is filled once. Hand-written sentences are also shown alone.
- The category is scored with macro-F1, the mean of F1 for each of the 11 categories and "nothing". "Not sure" counts as a miss. The goal is 0.80 for all sentences of the final split.
- The sets are small, so the score has an interval. It shows how much the score moves if other such sentences were picked.
- Final sentences are scored once, when everything is chosen. `--final` writes each use into `evaluation/data/final_split.json`. The first set is used up and helps to choose since then, so `--split choosing` has 149 sentences: the choosing split and the first final split.
- The second final set is `evaluation/data/final_sentences_2.txt`: 96 sentences, 8 for each category and 8 that ask for nothing. They were written separately, without seeing the examples or the method, but not by people who use the app. This set is used up now too.

### Rules only

The rules use word lists and patterns. Their words for categories come only from the lists of the app and from the tuning sentences, and a test checks that.

| Sentences | Number | Macro-F1 | Interval | Not sure |
|---|---|---|---|---|
| Tuning | 79 | 1.00 | | 0 |
| Choosing | 79 | 0.40 | 0.27 to 0.48 | 46 |
| Choosing, by hand only | 52 | 0.38 | 0.23 to 0.47 | 31 |

The tuning score means nothing, because the lists were made from these sentences. With new sentences the rules mostly don't know the words. Prices (18 of 18) and times (13 of 14) are read well, because there are few ways to write them.

### The meaning of a sentence, first version

`app/needs/meaning.py` uses [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) (Apache License 2.0), a small open model that turns a sentence into 384 numbers. Each category has the average of its tuning sentences and its label in the app. The closest average wins. The category that the rules read gets 0.1 more, and with a lead below 0.01 the answer is "not sure". Everything else, such as the price, still comes from the rules.

72 ways were compared on the choosing sentences, and then a few limits for "not sure": the closest 1, 3 or 5 examples, the best two of each category, averages and a small classifier, each with more or fewer examples, with or without the words after "not", and with or without the rules. The best ones differ by less than chance does with 79 sentences, so a simple one of them was taken.

| Choosing sentences | Number | Rules | Meaning | Interval | Not sure |
|---|---|---|---|---|---|
| All | 79 | 0.40 | 0.63 | 0.52 to 0.72 | 9 |
| By hand only | 52 | 0.38 | 0.63 | 0.49 to 0.74 | 6 |
| All, with a typing mistake | 79 | 0.38 | 0.57 | 0.46 to 0.66 | 5 |

It is 0.23 better than the rules (0.13 to 0.35), so it is worth its size. These scores are a little too good, because the way was chosen with the same sentences.

The model runs only in the image of `infra/needs`, never in the web app:

```bash
docker build -f infra/needs/Dockerfile -t instead-needs .
docker run --rm --network none --memory 512m \
  -v "$PWD/evaluation:/srv/instead/evaluation:ro" \
  -v "$PWD/simulation:/srv/instead/simulation:ro" \
  instead-needs python -m evaluation.reading --split choosing --reader meaning
```

- The model file has a fixed revision and checksum. It is downloaded only while the image is built.
- ONNX Runtime stays at 1.28, because newer versions send data about their use to Microsoft by default. `ORT_DISABLE_TELEMETRY` is also set.
- The model file is made for Intel and AMD processors. It was not tried on ARM.

### First final result

**The goal of 0.80 is missed: the macro-F1 on the final sentences is 0.52 (0.39 to 0.61).** They were scored once, on December 24, 2026, after everything was chosen. Nothing was changed after that.

| Final sentences | Number | Rules | Meaning | Interval | Not sure |
|---|---|---|---|---|---|
| All | 70 | 0.16 | 0.52 | 0.39 to 0.61 | 8 |
| By hand only | 53 | | 0.51 | 0.37 to 0.62 | 7 |
| All, with a typing mistake | 70 | | 0.41 | 0.26 to 0.51 | 9 |

39 of 70 categories are right, 23 are wrong and 8 are "not sure". F1 is best for sports (0.86), coffee, repairs and transport (0.75 each), and 0 for groceries and "something else".

| Value | Found | Wrong or made up |
|---|---|---|
| Highest price | 12 of 13 | 1 |
| Time | 14 of 14 | 0 |
| Days | 9 of 11 | 0 |
| Needs | 3 of 11 | 0 |
| Left out | 11 of 15 | 2 |

The kinds of mistakes:

- **Close categories:** "farmers market at 8 am" is groceries and was read as meals. All four mistakes with groceries are like this.
- **A thing and what is done with it:** "case for an old phone" is shopping and was read as repairs, like "belt that isn't leather".
- **Something else:** "have a letter translated" and "post office at 4:30 pm" have little in common, so their average says little. None of the four was found.
- **Asks for nothing:** "the bus driver was so kind to me" was read as transport. Five of six such sentences were missed.
- **Needs in other words:** "plant based" and "for our whole club" are not in the word lists.

So a category from a sentence can be wrong almost half of the time, and whatever uses it has to allow for that. More tuning sentences, best written by other people, would probably help most. The final sentences are known now, so a later version needs new ones.

### More examples

The first version had about 7 examples for each category. `app/needs/more_examples.txt` adds 421, so that each has 35 or more. They were written from what a category means in the app: what shops sell, what people do there, questions, short pieces, complaints, and remarks that ask for nothing. None is close to a sentence that measures, and a test checks that.

With the same model and averages, the macro-F1 on the 149 choosing sentences went from 0.61 to 0.78 (0.69 to 0.84). The rules also know more ways to say a need and to leave something out, and read "thirty five dollars" as 35 and not as 5.

### A classifier

Averages, the closest examples and a small linear classifier were compared on the same vectors. For "something else" and "asks for nothing", a limit was also tried: they win when no other category is close enough. Each way got its settings from four fifths of the 149 choosing sentences and was scored on the rest, in 20 rounds. Sentences about the same subject stayed together. The mean macro-F1:

| Way | First examples | More examples |
|---|---|---|
| Average of each category | 0.62 | 0.78 |
| Average, with a limit | 0.65 | 0.78 |
| Closest examples | 0.50 | 0.75 |
| Linear classifier | 0.57 | **0.85** |
| Linear classifier, with a limit | 0.61 | 0.78 |

So the examples helped most, and then the classifier. Larger open models were tried in the same way, with more examples:

| Model | File | Memory | Best way | Macro-F1 |
|---|---|---|---|---|
| all-MiniLM-L6-v2 (used) | 23 MB | 190 MB | Classifier | 0.85 |
| all-MiniLM-L12-v2 | 34 MB | 215 MB | Classifier | 0.80 |
| all-mpnet-base-v2 | 110 MB | 326 MB | Average | 0.82 |
| bge-base-en-v1.5 | 110 MB | 321 MB | Classifier | 0.86 |

The largest one is not clearly better, so the small one stays. This comparison was made once and is not part of the project.

Version two is therefore a softmax regression with small weights. The category that the rules read gets 0.2 more, and with a lead below 0.02 the answer is "not sure". `app/needs/training.py` makes the weights from the examples, and they are saved in `app/needs/weights.json`. A test fails if the examples change without new weights:

```bash
docker build -f infra/needs/Dockerfile -t instead-needs .
docker run --rm --network none instead-needs python -m app.needs.training > new-weights.json
mv new-weights.json app/needs/weights.json
```

| Choosing sentences | Number | Rules | Version two | Interval | Not sure |
|---|---|---|---|---|---|
| All | 149 | 0.33 | 0.84 | 0.76 to 0.89 | 7 |
| By hand only | 105 | 0.26 | 0.82 | 0.73 to 0.88 | 6 |
| All, with a typing mistake | 149 | 0.31 | 0.71 | 0.61 to 0.77 | 5 |

Shopping is the weakest category (0.64). Typing mistakes still cost a lot.

These scores are too good. The author of the examples had seen the choosing sentences and the first final ones, and the rules were extended because of what they missed. Only new sentences can show how well it works, and "Second final result" has them.

**A limit:** the sentences of all splits, the examples and these rules have the same author. Nothing was added to the first version because of a choosing or final sentence, but an author can't forget them. This can make the scores better than they would be with sentences of other people.

### Second final result

**The macro-F1 on 96 new sentences is 0.85 (0.77 to 0.92), and the goal is 0.80.** They were scored once, on December 24, 2026, with the classifier as it is saved here. Nothing was changed after that. The lower end of the interval is below the goal.

| New sentences | Number | Rules | First version | Version two | Interval | Not sure |
|---|---|---|---|---|---|---|
| All | 96 | 0.38 | 0.71 | **0.85** | 0.77 to 0.92 | 2 |
| All, with a typing mistake | 96 | 0.38 | 0.68 | 0.80 | 0.70 to 0.87 | 6 |
| Without those close to an example | 89 | | | 0.84 | 0.75 to 0.90 | 2 |

Version two is 0.48 better than the rules (0.39 to 0.61) and 0.14 better than the first version (0.07 to 0.23).

**These sentences are easier than the first final ones.** The first version has 0.71 here and had 0.52 there. So 0.85 and 0.52 can't be compared, and the fair gain is the 0.14 on the same sentences.

81 of 96 categories are right, 13 are wrong and 2 are "not sure":

| F1 | Categories |
|---|---|
| 1.00 | Entertainment, sports, transport |
| 0.80 to 0.93 | Personal care, something else (0.93 each), repairs (0.88), places to study (0.86), shopping (0.82) |
| Below 0.80 | Meals (0.78), coffee (0.71), groceries and nothing (0.67 each) |

The other values are read less well than before, because these sentences say them in more ways:

| Value | Found | Wrong or made up |
|---|---|---|
| Highest price | 11 of 14 | 0 |
| Time | 12 of 17 | 1 |
| Days | 6 of 7 | 0 |
| Needs | 13 of 18 | 0 |
| Left out | 7 of 15 | 6 |

The kinds of mistakes:

- **Food in four categories:** "halal chicken to cook at home" was read as meals, and "oat milk flat white" as groceries.
- **Taken for a remark:** "chai around 8 pm" and "guitar amp keeps buzzing" were read as asking for nothing. Their time is then lost too: three of the five missing times.
- **What is left out counts as the topic:** "want to write my essay, not in a cafe" was read as coffee.
- **Prices without a currency:** "under 25" and "no more than 40 an hour".
- **Needs in other words:** "drop off", "plugged in" and "my whole floor".
- **Too many words for what is left out:** "buying a membership" instead of "membership" counts as wrong. "Don't want to buy a new one" is not a wish to leave something out.
- **Night and morning:** "1 in the morning" was read as morning, and is late night here.

Seven sentences share 0.45 or more of their three-letter pieces with an example, though neither author saw the other's: "pickup basketball games" and "pickup basketball" are the closest, with 0.74. Without the seven, the score is 0.84.

This ends the work on reading sentences. About one category in six is still wrong, so whatever uses it has to allow for that.

### Saving what was read

`app/needs/worker.py` runs in the same image. For each sentence it saves the reading in `need_readings` and the meaning as a vector in `need_vectors`, each with the name of its method:

```bash
python -m flask --app run.py db upgrade
READER_DATABASE_PASSWORD=local-only python -m flask --app run.py needs set-up-role
docker compose -f infra/compose.yaml up --build --detach --wait needs
```

- Both belong to a sentence, so they exist only for invented areas and are deleted together with the event.
- Each sentence is read once. With another `METHOD` or `VECTOR_METHOD` in `app/needs/saving.py`, all of them are read again. Run only one version at a time.
- It has its own process and database role, and at most half a processor. The worker that counts events does not wait for it, and the totals don't use the readings.
- The role can read sentences and write readings and vectors, and nothing else. After an update that adds a table, run `needs set-up-role` again before the new container starts.
- [ADR 9](adr/0009-sentence-vectors.md) explains the vectors and how similar sentences are found.

## In a database

```bash
python -m simulation load simulation-data/demo-1
python -m simulation remove
```

- `load` works only with `APP_ENV` set to `development`, `test` or `demo`. It moves the calendar by whole weeks, so that a Saturday stays a Saturday. The last day is the most recent Sunday before today.
- Events of the last three weeks go into the same tables as real ones and wait in the outbox. The relay and the worker count them. Older days are loaded as finished totals, because real events of that age would be deleted.
- Late and repeated events are sorted out while loading, as the database would do. The relay then sends each event that is left.
- Sentences are in `need_phrases`. The database refuses one for a real area, and deletes it together with its event, so within 30 days. The event contract and Redis have no place for text.
- The person codes start with `invented-`, so `remove` finds all of them. It deletes both towns, and also requests that demo people made there by hand.

`demo` puts about 3,750 events and 450 finished totals into the database. The relay and the worker counted them in one to two minutes on a 2017 laptop, and every total matched a direct count.

## Grouping similar sentences

A category is wide: "groceries" holds both import shops and delivery. `app/needs/grouping.py` looks for smaller groups by meaning. This compares it with another way and with two simple ones:

```bash
docker run --rm --network none \
  -v "$PWD/evaluation:/srv/instead/evaluation:ro" \
  -v "$PWD/simulation:/srv/instead/simulation:ro" \
  instead-needs python -m evaluation.groups read --split choosing > sentences.json
pip install -r requirements-evaluation.txt
python -m evaluation.groups compare sentences.json
```

- **Category** and **category and values** use only what was read: the category, and also the needs, the time and the price range.
- **Nearest center:** a sentence joins the closest group, or starts a new one if the similarity is below a limit.
- **HDBSCAN** looks for dense places among all sentences, and leaves out what belongs nowhere. It works on different sentences, because many copies of one sentence look like a dense place of their own.
- Both ways by meaning were tried within one category, and within one category with the same needs. For all categories together they were much worse on the tuning sentences.

They get the sentences of the last four weeks of the `demo` towns, with the seeds 1 to 5, as the reader reads them. So its mistakes count too.

**ARI** (adjusted Rand index) says how well the groups agree with the subjects of the answer key: 1 is the same, and 0 is no better than chance. A sentence without a group counts as a group of its own.

The limit (0.35) and the smallest cluster (3) are those with the best mean of both ARI columns on the tuning sentences. HDBSCAN reacts strongly to its setting: with 5 instead of 3, its ARI there falls from 0.89 to 0.68. Before the choosing sentences were scored, the rule was: HDBSCAN has to lead by 0.05 in both columns to be worth its extra library.

| ARI: all sentences, each different one once | Tuning | Choosing | Final, scored once |
|---|---|---|---|
| Category | 0.85, 0.76 | 0.40, 0.38 | 0.43, 0.38 |
| Category and values | 0.53, 0.50 | 0.50, 0.46 | 0.27, 0.27 |
| Nearest center | 0.78, 0.83 | 0.46, 0.45 | 0.47, 0.43 |
| HDBSCAN | 0.89, 0.87 | 0.42, 0.33 | 0.51, 0.42 |
| **Nearest center, same needs** (chosen) | 0.77, 0.87 | **0.56, 0.49** | **0.42, 0.40** |
| HDBSCAN, same needs | 0.82, 0.88 | 0.41, 0.34 | 0.47, 0.39 |

And what the chosen way gives, next to HDBSCAN with the same needs:

| | Choosing | Final |
|---|---|---|
| Sentences in no group of 5 people | 34%, HDBSCAN 27% | 37%, HDBSCAN 28% |
| Groups of at least 5 people | 13, HDBSCAN 25 | 13, HDBSCAN 15 |
| Their sentences about the main subject | 77%, HDBSCAN 80% | 80%, HDBSCAN 75% |
| Subjects of 5 people or more that have a group | 8 of 18, HDBSCAN 9 | 6 of 17, HDBSCAN 8 |
| Same groups after a new week | 1.00, HDBSCAN 0.87 | 1.00, HDBSCAN 0.88 |
| Same groups without the oldest week | 0.83, HDBSCAN 0.74 | 0.72, HDBSCAN 0.92 |
| Same groups in another order | 0.85, HDBSCAN 1.00 | 0.78, HDBSCAN 1.00 |

**The nearest center is used.** HDBSCAN did not lead on the choosing sentences, and on the final ones it leads in one column only. The nearest center needs no library, takes about a tenth of a second for 900 sentences, and keeps its groups when new sentences come, because only new ones are placed.

### What this shows, and what not

- **The groups are rough.** On the final stories, the chosen way is no better than the category alone (0.42 and 0.43). About one sentence in five of a group is about something else, and most smaller subjects get no group. So a group may add a detail to a need, and must never decide anything.
- **The towns are grouped at once here.** The app adds new sentences each day to the groups it has ([ADR 10](adr/0010-groups.md)), and sentences older than 30 days go. How groups change over many weeks is not measured.
- **No way is best everywhere.** The order of the rows changes from split to split, and the differences are often smaller than those between two versions of the towns (0.34 to 0.49 for the chosen way on the final stories).
- **A few subjects decide the score.** Each split has 32 to 40 subjects, but the 5, 5 and 3 large ones make up more than half of the sentences. In the tuning stories each large one has its own category, so there the category alone is nearly right.
- **The choosing sentences were scored twice.** After the first time, the ways with the same needs were added, because "category and values" was better than both. Their settings come from the tuning sentences.
- **The final sentences were not unseen.** They helped to choose the reader. For the groups they were scored once, and nothing was changed after that.
- **The model is small.** The median similarity of two tuning sentences about one subject is 0.45, and for one in 20 pairs about different subjects it is above 0.39.

## Demand from week to week

`flask demand trends` compares the last whole week of each category with the average of the three weeks before it. A week counts signs of demand and not people, and it adds up only numbers that the report of single days shows. So small totals are missing in it. This scores the trends, and tries forecasts for the next week:

```bash
python -m evaluation.trends --split choosing
```

It uses the `demo` towns with the seeds 1 to 5, and takes about 2 minutes. A week is scored only if the four weeks before it have at least 20 signs on average. The smaller categories never have that, so few are left: three in tuning, one in choosing and one in final.

### No forecast is shown

The numbers are the average miss, in signs for one week.

| Forecast | Tuning, 120 weeks | Choosing, 7 weeks | Final, 40 weeks, scored once |
|---|---|---|---|
| Same as last week | 11.8 | 10.7 | 8.1 |
| Average of 2 weeks | 10.4 | 7.1 | 8.0 |
| **Average of 4 weeks** | 9.9 | 7.0 | **7.8** |
| Average of 6 weeks | 10.1 | 6.8 | 7.5 |
| Smoothing, 0.2 | 10.1 | 6.6 | 7.8 |
| Smoothing, 0.4 | 9.8 | 7.4 | 7.5 |

After the tuning stories, the average of 4 weeks was the candidate, as the simplest that was not clearly worse than another. The rule was also set then: a forecast must miss by at least 10% less than "same as last week", on the choosing and on the final stories. On the final ones it was only 4% better. So the app shows no forecast.

### How often a trend is wrong

A trend is "up" or "down" only if the last week is at least 2.5 steps of chance away from the average. In most stories the demand stays the same, so each clear trend there is a mistake.

| Stories | Weeks | Wrongly up or down |
|---|---|---|
| Tuning | 90 | 7 |
| Choosing | 13 | 2 |
| Final, scored once | 43 | 5 |

- **About one steady week in ten gets a wrong trend.** Pure chance would give about one in 80. Leaving out small totals and rounding the others makes the weeks less even.
- **Only large changes show.** With 40 signs in a usual week, the last one must have less than 22 or more than 58.
- **Real changes were hardly tested.** Only the films in the tuning stories change over time, and there 12 of 44 weeks got a trend.
- **The towns have no holidays or terms.** Real demand changes in ways that these stories don't have.

## Finding gaps

`app/gaps` compares needs with the catalog, and `docs/adr/0008-gaps.md` explains its rules. This scores its decisions against the answers of the towns:

```bash
python -m evaluation.gaps --split choosing
```

It needs a migrated database without the towns, loads them and removes them again. It uses the `demo` towns with the seeds 1 to 5, and takes about 10 minutes.

- **A gap is right** if the answer for this need is "gap". A need that is partly covered is not a gap.
- **Searches alone** is the simple way to compare with: at least 5 people search, at least 5 answer, and less than half of them found something. The limit comes from the tuning stories, where any limit from 0.2 to 0.7 works.
- **Goal:** 0.80 for precision and for recall.

| Stories | Needs | Real gaps | Catalog: precision, recall | Searches alone: precision, recall |
|---|---|---|---|---|
| Tuning | 6 | 1 | 1.00, 1.00 | 1.00, 1.00 |
| Choosing | 5 | 1 | 1.00, 1.00 | 0.25, 1.00 |
| Final, scored once | 4 | 2 | **1.00, 1.00** | 0.91, 1.00 |

Each need is in 5 versions of the towns, with the same result each time. In the choosing stories, searches alone call three more needs a gap: import groceries, which exist farther away, and nails and rides, where the catalog knows too little. Both needs with unknown supply in these stories were called "unknown" or "said no". The need of only 3 people never showed.

### What this does not show

- **It is close to a test of the code.** The answers follow the same written rule as the decisions, and the towns were made to have clear answers. A perfect score shows that the rule works through events, groups, hours and distances. It does not show that the rule is right for a real town.
- **The sets are very small.** There are 4 real gaps in all splits, and other seeds change the people and events, but not the stories.
- **The final stories were not unseen.** They are described above, and an early trial of the finished rules showed the decisions about them. No rule was changed after that trial.
- **Days are easier here than in life.** Invented people ask on the days on which they want something.
- **Sentences are left out.** They can't make a gap, whatever is read from them. The database also refuses it.

### With damaged data

Some offers of the choosing stories lose data, at random and 10 times for each seed. "False" counts the needs without a real gap that were called one.

| Damage | Offers | Gaps still found | False gaps | Supply not known |
|---|---|---|---|---|
| None | | 5 of 5 | 0 of 20 | 10 of 25 |
| No price | 50% | 50 of 50 | 0 of 200 | 101 of 250 |
| Availability and needs not known | 10% | 16 of 50 | 0 of 200 | 134 of 250 |
| | 50% | 0 of 50 | 0 of 200 | 154 of 250 |
| Old | 10% | 24 of 50 | 0 of 200 | 126 of 250 |
| | 50% | 0 of 50 | 0 of 200 | 152 of 250 |
| Not in the catalog at all | 50% | 50 of 50 | 2 of 200 | 100 of 250 |
| | 75% | 48 of 50 | 11 of 200 | 109 of 250 |
| Just the offers that fit are not in the catalog | | 0 of 5 | **5 of 20** | 20 of 25 |

- **Missing or old data never makes a false gap,** in any split. It turns gaps into "not known", and quickly: one old offer that might fit is enough. So real gaps stay hidden until the catalog is kept up to date.
- **A shop that the catalog doesn't know can make a false gap.** No rule can see it. Only the answers of people help a little: if most find something, the result is "unclear". Before a gap is shown to anyone, it should say how many offers it is based on.

## The order of opportunities

`flask opportunities find` ranks what is missing, and [ADR 11](adr/0011-opportunities.md) explains the formula. This compares its order with graded answers:

```bash
python -m evaluation.opportunities --split choosing
```

It uses the `demo` towns with the seeds 1 to 5, and takes about 3 minutes. The needs of both towns are ranked in one list.

- **The grade** of a need is the number of people times the part that nobody covers: 3 from 40 people, 2 from 20, 1 below that, and 0 if nothing is known to be missing. This was written down before the first score.
- **NDCG@5** compares the first five needs with the best possible order. 1.00 is the best. An important need that is not listed costs points.

| Order | Tuning | Choosing | Final, scored once |
|---|---|---|---|
| All needs, by searches | 0.55 | 0.76 | 0.81 |
| All needs, by people who asked | 0.48 | 0.65 | 0.85 |
| Version 1 | 1.00 | 0.64 | 0.92 |
| **Version 2** | 1.00 | 0.89 | **0.94** |
| Version 2, partly covered needs mixed with the gaps | 1.00 | 0.89 | 0.94 |
| Version 2, with the quality of the catalog in the score | 1.00 | 0.89 | 0.94 |
| Opportunities of version 2, only by people who asked | 1.00 | 0.79 | 0.94 |
| Opportunities of version 2, by expected customers | 1.00 | 0.79 | 0.94 |

"Expected customers" is the number of people who asked, times the share that found nothing.

### What this shows, and what not

- **Version 1 lost on the choosing stories**, 0.64 against 0.76 for sorting by searches. It could not list groceries that exist only 9 km away. The scope was changed after seeing that, so 0.89 is too optimistic for version 2. On the final stories nothing was changed afterwards.
- **Choosing what to list matters more than the formula.** On the final stories, the same list sorted only by people is just as good (0.94). So these towns don't show that the formula is better than that.
- **The orders of version 2 make no difference here.** So the first one stays: likely gaps, then partly covered needs, then what people say no to. The quality of the catalog stays beside the score, as a reason to be more or less sure.
- **Partly covered needs are often missed.** On the final stories, the weekend repairs in Fennimoor were listed in 1 of 5 versions of the towns. In the others, not more people said "not found" than "found".
- **There are very few cases.** Only 1, 2 and 3 stories in tuning, choosing and final have something missing, and in most of them the grade is 3. Other seeds change the people, but not the stories.
- **The weights are not tested.** They are set by hand. Only offers that work or don't work in real life could show if they are right.

## Search after Phase 2

Phase 2 was not meant to change search. To check that, the 13 sealed questions about the invented town Larkmere were scored with the code before it (commit `d7f44f0`) and after it (`2ed2d4d`). They had not been used before.

| | Before Phase 2 | After Phase 2 | Best possible |
|---|---|---|---|
| NDCG@5 | 0.832 | 0.832 | 1.000 |
| Firm needs in the top 3 | 67% | 67% | 85% |

Each of the 13 questions also scored the same in both runs. The runs were made in a separate copy of the code, so their two entries in `evaluation/data/sealed.json` were added by hand afterwards.

So search did not get worse on an invented town, without the AI step. This says nothing about live results, with real places and the assistant.
