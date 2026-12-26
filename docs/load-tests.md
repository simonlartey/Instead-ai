# Load tests

How fast is the app when many people use it at once, and what gets slow first?

```bash
python3 -m loadtest
```

It needs only Docker, takes about 8 minutes and starts from nothing. It has its own containers, volumes and invented data, and deletes them at the end. Your development database and the demo are never touched.

## What it does
1. Starts PostgreSQL, Redis and the web app from `infra/compose.demo.yaml`, with the memory limits of the demo.
2. Loads the invented towns of the profile `bench` with seed 1. They are the same each time: about 27,000 events from the last days, more than 200 shops, 14 opportunities and 10 offers.
3. Adds 100 owners and 100 guests, each with an account.
4. Lets 20, 50 and 100 of them use the app at once, for 30 seconds after 5 seconds that don't count. Three rounds, each in another order.

Half of the people are owners who open the pages of the business portal. The other half are guests who open the dashboard, their requests, offers and messages, claim a place and search. Everybody asks for something every 0.6 seconds, which is close to the most that the request limits allow. So 100 people ask for up to 167 pages a second. Real people are much slower.

## What it notes
`docs/results/load-<label>.json` has the time of each page (p50, p95, p99 and the longest), requests a second, errors, the CPU and memory of each container, the time of the database, the slowest statements, the commit and the computer.

`--processes 1` runs the app as one process, and the default is 2.

The table shows the round in the middle for each number, and next to it the worst p95. The goal counts as met only if the worst round meets it: **p95 of the portal below 500 ms with 20 people**. There is no goal for 50 and 100 people. They show where the limit is.

## Results
Measured on 25 December 2026 on an Intel i5-7360U laptop, with 2 CPUs and 3.9 GB for Docker. No request failed in any run. The files are in `docs/results/`: `load-before`, `load-before-quiet`, `load-after`, `load-after-quiet`, `load-1-process` and `load-2-processes`, in the order of the tables.

**The goal is met with two web processes, in the one run there is, and missed with one.** Portal pages, 20 people, p95 of each round:

| Version | Processes | Round 1 | Round 2 | Round 3 | Goal: all below 500 ms |
| --- | --- | --- | --- | --- | --- |
| Before "read less" (`f0a13b2`) | 1 | 565 ms | 1,508 ms | 707 ms | missed |
| The same, second run | 1 | 563 ms | 649 ms | 794 ms | missed |
| After "read less" (`4c7c74f`) | 1 | 511 ms | 583 ms | 462 ms | missed |
| The same, second run | 1 | 94 ms | 206 ms | 1,966 ms | missed |
| Shared chats (`c59b9db`), also searches | 1 | 331 ms | 1,161 ms | 538 ms | missed |
| The same version | 2 | 218 ms | 201 ms | 379 ms | **met** |

All pages together, middle round:

| Version | Processes | 50 people | 100 people |
| --- | --- | --- | --- |
| Before | 1 | 52 a second, p95 1,474 ms | 97 a second, p95 1,408 ms |
| Before, second run | 1 | 40 a second, p95 1,647 ms | 40 a second, p95 3,286 ms |
| After | 1 | 53 a second, p95 1,564 ms | 51 a second, p95 2,594 ms |
| After, second run | 1 | 53 a second, p95 2,251 ms | 65 a second, p95 1,877 ms |
| Shared chats | 1 | 51 a second, p95 1,408 ms | 47 a second, p95 2,818 ms |
| Shared chats | 2 | 63 a second, p95 1,431 ms | 57 a second, p95 2,476 ms |

**What gets full first is probably the CPU of the web app.** With 50 and 100 people it mostly used 80 to 109% of one CPU, and PostgreSQL 19 to 28% (first runs). The web app used about 145 MB with one process and 255 MB with two.

**How far to trust this:**
- The laptop was in use, and rounds of the same test differ by up to 16 times. So small differences mean nothing here.
- "Read less" probably helps, but this does not prove it. With 100 people it was slower in the first comparison and faster in the second. In the second one, the version before it started on a busier computer.
- A second process helps most with 20 people. With 50 and 100, two processes and everything else share two CPUs.
- Two processes were measured once.

## What it does not tell
- **Everything runs on one computer,** also k6, which plays the people. They share its CPUs, so a server of its own would be faster.
- **There is no real network.** A real page also needs time to travel.
- **Searches use invented places and no AI.** The time shows only our own part. With Google and OpenAI, most of the time is spent waiting for them.
- **The data is invented.** Its size is chosen, and a real town could have another mix.
- Numbers from two computers can't be compared. Compare two versions on the same one.
