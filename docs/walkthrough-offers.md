# From a need to the counter

Cleo wants a late meal for $10 and finds none. Two days later she eats noodles that a shop makes because she and others asked. This is that way, step by step.

```text
Request → opportunity → offer → review → interest → published → message → claim → code → results
 Cleo        Ada         Ada     admin    people       Ada      messenger  Cleo   Ben     Ada
```

## See it happen
With Docker and Python, and invented people only:

```bash
docker compose -f infra/compose.demo.yaml up --build --detach --wait
docker compose -f infra/compose.demo.yaml exec web flask --app run.py demo demand --people 60 --days 28
docker compose -f infra/compose.demo.yaml exec web flask --app run.py daily
python3 infra/offer_story.py
```

The script signs in as Ada, Ben and Cleo and checks each step. The same script runs for every pull request, against the containers and again in the Python tests.

To do it by hand, open http://localhost:8000/login and use a private window for each person:

1. **Cleo** opens My Requests and asks for food, late at night, up to $10. Then she turns on "Tell me about offers for what I asked for".
2. **Ada** opens "Business portal" in the profile menu, picks the late meals under "What people can't find" and writes an offer. She leaves out the number of people who must want it first, because the demo has only three people. Then she submits and publishes it.
3. **Cleo** loads the page again. There is a number next to My Requests. She claims a place and shows her code.
4. **Ben** opens "Business portal". He sees only "Take a code", and types it in.
5. **Ada** opens "See what came of it".

## What happens inside

**1. The need.** Cleo's request counts only together with others. Ada sees a need when at least 5 invented people have it, or 11 real ones. ([Phase 1](walkthrough-phase-1.md), [ADR 8](adr/0008-gaps.md))

**2. The offer.** It goes through fixed steps, and what is not listed is refused. Each change names the version that Ada saw, so two managers can't overwrite each other. In a real town an admin reads the text first. (`app/offers/steps.py`, [ADR 16](adr/0016-offer-steps.md))

**3. Interest.** Ada can ask first if enough people would want it. The last yes that is needed makes the offer ready, in the same transaction. ([ADR 17](adr/0017-interest.md))

**4. The message.** Publishing saves a job in the same transaction. The messenger takes it and tells the people who asked and want messages. If it stops halfway, nothing was sent and it starts again. (`app/offers/messages.py`, [ADR 18](adr/0018-messages.md))

**5. The place.** A claim locks the offer, counts the places that are taken, and only then adds one. It is kept for 48 hours. (`app/offers/claims.py`, [ADR 19](adr/0019-claims.md))

**6. The code.** Only a hash of it is saved. Taking it locks the offer again and writes one row, whose key is the claim. (`app/offers/redemption.py`, [ADR 20](adr/0020-redemption.md))

**7. The results.** Told, claimed, came, and the need before and after. (`app/offers/results.py`, [ADR 21](adr/0021-results.md))

## What can go wrong

| What happens | Why it is still right |
|---|---|
| 100 people claim 10 places at once | They take turns at the lock. 10 get one and 90 are told that it is full. |
| Cleo clicks five times | The database allows one place for each person and offer |
| Her connection breaks after the claim | The same request ID returns the same place |
| She never comes | After 48 hours the place is free, without a job that has to run |
| Two of the staff take one code | The second one sees that it was used |
| Another shop tries the code | It looks like a code that was made up |
| The messenger is stopped | The job waits in the database, and no message is sent twice |
| Cleo turns messages off while one is made | The database deletes it, or refuses it |
| Ada ends the offer while people claim | Who was first keeps the place, and nobody comes after the end |

`python3 infra/crash_offers.py` makes the worst of these happen. It kills PostgreSQL in the middle of claims and codes, and everybody sends their request again until they have an answer:

| What it checks | Why it holds |
|---|---|
| Who was told yes before the crash still has the place | The answer is sent only after the commit |
| Exactly 10 places are taken, although 60 people tried again and again | The same request ID gives the same claim, and the places are counted under the lock |
| Each code works once, also if its answer was lost | The redemption is found again by its request ID |
| Each person has one message, although the messenger was killed while it wrote them | The messages and the end of the job are one transaction |
| A deleted person does not come back when 500 old events are sent again | An event that is gone has nothing to be counted |

## Questions an interviewer may ask

**Why a lock and not a counter?** A counter has to be right after each claim, cancel, expiry and deleted account. Counting the rows is always right, and an offer has at most 1,000. The price is that claims of one offer happen one after the other.

**Why PostgreSQL for the messages and not Redis?** The job has to be saved together with the offer. With two systems one of them can miss it. There are few messages, so one table is enough. The events of Phase 1 are many, and go through Redis.

**What if the lock is held for long?** Only short transactions take it, and none of them calls another service.

**Did the offer help?** We don't know, and the page says so. It shows the numbers before and after. To know the cause, some people would have to be left out by chance.

**What did you not build?** Payments, emails, a camera for the codes, a waiting list, and a sign-up for businesses. Somebody with two accounts can get two places.
