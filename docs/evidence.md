# What was tested, and how to test it again

Each number has a command and a place where the method is written down. A few things first:

- **All people, shops, requests and offers are invented.** Nothing here says how Instead does with real people.
- Numbers of speed belong to one computer. Compare two versions on the same one.
- Known failures are [below](#what-does-not-work-or-is-weak), not in a footnote.

Everything needs Docker, or the setup of [the README](../README.md#getting-started). Nothing uses a real account or a paid service.

## Nothing is counted twice or lost

| Result | Command | More |
| --- | --- | --- |
| 100 people ask for 10 places at once: exactly 10 get one | `pytest tests/test_offer_claims.py` | [ADR 19](adr/0019-claims.md) |
| One code, sent 8 times at once by two of the staff, is taken once | `pytest tests/test_offer_redemption.py` | [ADR 20](adr/0020-redemption.md) |
| 1,634 valid events, while the relay and the worker are killed and Redis is wiped: 0 of 122 totals differ from a direct count | `python3 infra/crash_demo.py` | [ADR 3](adr/0003-outbox-and-redis-streams.md) |
| 5,000 events, while the relay is killed five times: each is sent at least once | `go test -run TestKilledRelaysLoseNothing .` in `services/events` | [Events service](../services/events/README.md#tests) |
| The messenger and PostgreSQL killed in the middle of messages and claims: each person has one message, and nobody has two places | `python3 infra/crash_offers.py` | [Offers](walkthrough-offers.md) |
| Two web processes share one limit and one chat | `pytest tests/test_shared_limits.py tests/test_shared_chats.py` | [ADR 24](adr/0024-shared-limits.md), [ADR 25](adr/0025-shared-chats.md) |

## Nobody sees or keeps what they should not

| Result | Command | More |
| --- | --- | --- |
| A query that forgets the business finds nothing of others, because PostgreSQL refuses | `pytest tests/test_tenant_rows.py` | [ADR 22](adr/0022-tenant-rows.md) |
| When Redis stops, limits get stricter and not looser, with the one exception in ADR 24 | `pytest tests/test_shared_limits.py` | [ADR 24](adr/0024-shared-limits.md) |
| After an account is deleted, every column of every table is searched for the person | `pytest tests/test_delete_account.py` | [ADR 27](adr/0027-delete-account.md) |
| A deleted account stays deleted after an old backup is restored | `python3 infra/check_runbook.py` | [Restore](runbook/restore.md) |
| No page loads a script from elsewhere or runs code inside a page | `pytest tests/test_security_headers.py` | [ADR 28](adr/0028-security-headers.md) |

[The threat model](threat-model.md) says what this protects from, and what it does not.

## It can be repaired

`python3 infra/check_runbook.py` starts a demo, breaks it, and runs the commands of [the runbook](runbook/README.md) as they are written: a backup, a lost disk, a restore into an empty database, a stopped worker, and Redis and PostgreSQL killed. It prints how long each repair took. These times are from one run of the CI job on 25 December 2026, with little and invented data. More data takes longer to restore.

| What broke | How long the way back took |
| --- | --- |
| The messenger, killed while it wrote messages | Everybody had their message 2.2 s after it started again |
| PostgreSQL, killed while 60 people claimed places | Back after 0.8 s, and the first person had an answer after 1.1 s |
| The disk of PostgreSQL, lost | 34.8 s for the whole page about restoring |
| PostgreSQL, killed | 8.1 s for its page |
| Redis, killed | 8.0 s for its page. The app went on without it |

**This check found a fault in the runbook itself.** The first version did not stop the receiver of events, so the restore could not finish. A stand-in for Docker had not shown it, and the CI job with real Docker did.

## How fast it is

With 20 concurrent simulated users, 95% of the portal's API requests were answered within 379 ms in the slowest of three rounds, with two web processes. The goal was 500 ms. **With one process, which is the default, the goal was missed** in all five runs. With 50 and 100 simulated users, p95 over all requests was 1.4 to 3.3 seconds in the middle round of each run, and up to 15.6 seconds for the portal in the slowest single round. No request failed. `python3 -m loadtest` measures it, and [the load tests](load-tests.md#results) have every round, what gets full first, and how far to trust it.

## It works for a person

`npm test` in `browser/` takes an offer from the need to the counter with three people in a real browser, uses every page of the dashboard, and checks the pages with axe for the rules of WCAG 2.2 A and AA, on a laptop and a phone. axe finds only some of the barriers, so this does not prove full compliance.

## How good the guesses are

| Result | Command | More |
| --- | --- | --- |
| Reading what a sentence asks for: macro-F1 0.85 on 96 sentences (0.77 to 0.92) | `python -m evaluation.reading --split choosing` | [Evaluation](evaluation.md) |
| Search on an invented town: NDCG@5 0.832 on 13 sealed questions, the same before and after this work | `python -m evaluation` for the open questions | [Evaluation](evaluation.md#search-after-phase-2) |
| Which need comes first: NDCG@5 0.94, only 3 stories | `python -m evaluation.opportunities --split choosing` | [Evaluation](evaluation.md) |
| Missing offers: every gap found and none made up, but there are only 4 and they follow the same rule as the code | `python -m evaluation.gaps --split choosing` | [Evaluation](evaluation.md) |

The final splits were scored once. Running them again would not be a test any more, so the commands show the choosing splits.

## What was tried and did not help

- **A forecast of demand** was only 4% better than "the same as last week". It was left out ([trends](evaluation.md)).
- **Grouping sentences by meaning** found groups no better than the category alone (0.42 and 0.43). Groups only add detail to a page ([ADR 10](adr/0010-groups.md)).
- **The formula for the order of needs** is on the final stories no better than sorting the same list by people.
- **Go instead of Python for events** is not needed for speed at this size. It is steadier under load ([ADR 2](adr/0002-go-for-ingestion-and-relay.md)).
- **Announcing modules early** did not make the dashboard faster ([ADR 29](adr/0029-dashboard-modules.md)).
- **Semantic search over places** was never built. Google does not allow keeping its descriptions, and Instead has too few of its own.

## What does not work or is weak

- **Reading sentences missed its goal the first time** (0.52, goal 0.80). The 0.85 is from a second try with new and easier sentences, so the two can't be compared.
- **"Not" is often missed:** 7 of 15 sentences that rule something out were read right.
- **Weekend needs that are partly covered** were listed in 1 of 5 versions of an invented town.
- **One web process is too slow for 20 busy people** on the laptop that was measured. Two were fast enough, in one run.
- **White on the gold of some buttons** has a contrast of 2.9, and 4.5 are asked for.
- **The dashboard asks for 26 more files** since it has modules, and was ready after 150 ms instead of 70 ms on a development machine.
- **The menu on a phone stays open** after somebody chose a page, until they tap beside it.
- **Google's map, Google's places and the AI provider** are never part of a test. Stand-ins answer instead.
- **It has never run on a server** with real traffic, more than one computer or a real network.
