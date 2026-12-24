# From the button to the total

This is the path of one request. Ada wants meals late at night and presses **Save request**. The next morning, "Food and meals, late night" counts one person more.

```text
Browser → Flask → PostgreSQL → Go relay → Redis → Python worker → PostgreSQL → admin page
                  (the truth)            (delivery)               (the totals)
```

**1. The button.** The browser sends fixed choices to `POST /api/v1/needs`: a category, a time, perhaps a price. There is no free text, so Ada can't write anything personal by mistake.

**2. One transaction.** Flask saves the request. If Ada agreed to share demand, the same transaction saves an event and a line in the outbox, which means "this still has to be sent". Either all of it is saved or none. Without her agreement, only the request is saved. The event has no name or email, but a code that stands for her. (`app/demand/requests.py`, `app/demand/events.py`)

**3. The relay.** A small Go program looks for unsent lines, sends each event's ID to a Redis Stream, and then marks the line as sent. If it stops between these two steps, the event is sent twice. That is allowed. (`services/events`)

**4. The worker.** A Python program reads the ID and loads the event from PostgreSQL. In one transaction it writes a receipt for the event and counts the total again. Only then does it tell Redis that it is done. If the event arrives twice, the receipt is already there and nothing changes. (`app/demand/worker.py`, `app/demand/handling.py`)

**5. The total.** The worker does not add one. It asks: how many different people have an event for this area, day, category, time and signal? So Ada counts once, however often she asks, and late events do no harm. If she cancels, the event is deleted and the same count runs again. (`app/demand/totals.py`)

**6. The page.** `/admin/demand` shows finished days. If fewer people asked than the minimum (11 for a real town), it says "not enough data", the same as for nobody. Other numbers are rounded down, so one person more or less is rarely visible. (`app/demand/report.py`)

## What can go wrong

| What happens | Why the total is still right |
|---|---|
| The relay is killed after sending | It sends again, and the receipt stops the second count |
| The worker is killed after saving | Redis gives the ID to a worker again, and the receipt is there |
| Redis is wiped | Events without a receipt are sent again from PostgreSQL |
| Two workers count the same total | They take turns with a lock, and the second one sees the first one's event |
| An event can't be understood | It goes to the failed list, and the others go on |
| Ada stops sharing | Her code is deleted, her events go with it, and their totals are counted again |

See it happen, in a separate copy with invented people:

```bash
python3 infra/crash_demo.py
```

## Questions an interviewer may ask

**Is this exactly once?** No. Events are delivered at least once, and the receipt makes each one count once.

**Why not send to Redis directly from Flask?** Saving and sending are two steps. A crash between them would lose the event, or send one that was never saved.

**Why count again instead of adding one?** Adding is faster, but a repeat, a cancel or a late event can make it wrong, and nobody would notice. Counting again repairs itself. It costs one query for each event, which is fine for a town.

**Why two languages?** Go takes in many small events and delivers them. The worker shares its rules and tables with the app, so it is Python. [ADR 2](adr/0002-go-for-ingestion-and-relay.md) has the measurements.

**Is it anonymous?** Not completely, and it does not claim to be. [ADR 5](adr/0005-consent-and-privacy.md) lists what is protected and what is not.

**What happens after 30 days?** The events are deleted. Large totals stay as plain numbers for up to 180 days, and small ones are deleted.
