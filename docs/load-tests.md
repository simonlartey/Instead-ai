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

## What it does not tell
- **Everything runs on one computer,** also k6, which plays the people. They share its CPUs, so a server of its own would be faster.
- **There is no real network.** A real page also needs time to travel.
- **Searches use invented places and no AI.** The time shows only our own part. With Google and OpenAI, most of the time is spent waiting for them.
- **The data is invented.** Its size is chosen, and a real town could have another mix.
- Numbers from two computers can't be compared. Compare two versions on the same one.
