# Search

How a request in plain language becomes a list of places.

## From a request to results

```text
User request
    ↓
Request validation
    ↓
Intent extraction
    ↓
Places retrieval
    ↓
Hard-filter enforcement
    ↓
Fallback handling
    ↓
Relevance ranking
    ↓
Assistant response generation
    ↓
Search-session creation
    ↓
Dashboard rendering
```

## From a follow-up to new results

```text
Follow-up message
    ↓
Conversation orchestrator
    ↓
Decision provider
    ├── answer_existing
    ├── refine_results
    ├── run_new_search
    └── clarify
    ↓
Search or conversation update
    ↓
Session persistence
    ↓
Dashboard refresh
```

## Conversational follow-ups

Instead preserves the active search session and classifies follow-up messages into one of four actions:

- `answer_existing` — answer a question using the current recommendations;
- `refine_results` — merge additional constraints into the current search and retrieve updated results;
- `run_new_search` — search for a different kind of place while preserving relevant session context;
- `clarify` — ask a focused question when the follow-up is too ambiguous to act on safely.

A follow-up that only says "closer" or "cheaper" is handled without AI. In any follow-up that refines the results, these words always make the current limit stricter, and the other needs stay.

A follow-up that only adds known needs, such as "a place with wifi", is handled without AI too. The earlier request, its limits and the place it is near stay. A question such as "does it have wifi?" and a message with "not" or "without" still go to the assistant.

If the assistant's decision can't be used, for example because it names no change, a question is answered from the results on screen, and any other message starts a new search with the earlier request and the message together. If the assistant can't be reached, the answer says so, and the results stay. The log keeps the kind of error only.

## Searching near a named place

A request or follow-up such as "somewhere close to Logan Airport" is searched and measured from that place instead of the chosen location, and the answer says so with the address that was found. The place stays until the user names another one or asks for places near them. Words such as "near" do not set a limit in miles.

Each new place costs two Google requests: a text search for its ID, and a Place Details lookup of its location and address. The point is kept in the search session, so refining the results does not look it up again. If it cannot be found, distances stay measured from the chosen location and the answer says that instead.

## Structured, server-side filters

The backend validates and enforces structured filters for:

- `price_levels`;
- `open_now`;
- `minimum_rating`;
- `max_distance_meters`.

The dashboard supports multi-select filters and synchronizes visible filter state after conversational refinements.

## Result ranking and fallback handling

A request is read as a set of needs, and each place is checked against them:

- **Firm needs** are price, distance, minimum rating and open now. Price, distance and open now are read from the request by the assistant, and plain wording such as "within a mile" is also read without it, so these needs hold when the assistant fails. All four can be set with the dashboard filters or a follow-up, and a filter wins over the request. Places known to miss one are left out.
- **Soft needs** come from a fixed list, such as `quiet`, `outlets`, `vegan` and `late_night` (`app/models/soft_needs.py`). They never rule a place out.
- **A time other than now** is a firm need too. Each place is checked at that moment with its opening hours on its own clock, also across midnight (`app/services/opening_times.py`). Google's current hours, which include holidays, cover seven days. The regular hours are used after that. Missing hours are not known, and never closed. Plain times such as "past midnight", "until 1 am", "tonight after 10", "tomorrow at 9 am" and "24 hours" are read without AI (`app/services/time_reader.py`) and replace "open now". "Past midnight" means open for some time after midnight on the coming night. A follow-up keeps the time until it names another one or says "open now".
- Each need is **met**, **not met** or **unknown**. An unknown detail never counts as met, and does not rule a place out.

Places are ranked by the firm needs they meet and by being the right kind of place, then by how far they are past a distance limit, by matching words and soft needs, distance, and a rating that takes the number of reviews into account. Closed places come last when the user wants to go now. When no place meets every firm need, the closest ones are returned with a message that says what was missed.

Each result explains how it compares with every need, including the ones that are not confirmed. These reasons, and the answer above the results, are built from the place's details in the order shown, not written by AI. Google's place details do not cover needs such as quiet or outlets, so these are shown as not confirmed. Student tips are not used in ranking.

## Search-session continuity

An active search session stores:

- the original query;
- interpreted search intent;
- location;
- active filters;
- retrieved candidates;
- ranked results;
- conversation history;
- session identifier and creation time.

Sessions that were unused for two hours are removed. With `REDIS_URL` they are kept in Redis, so they survive a restart and work in every process. What came from Google is never saved there; a process that does not have the places looks them up again. Without `REDIS_URL` they are kept in memory.

This enables multi-step conversations without forcing the user to restart the search.
