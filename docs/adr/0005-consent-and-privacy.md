# 5. Consent, person codes and minimum group sizes

**Status:** Accepted, December 2026

## Problem
Businesses should learn what a community wants without learning what any one person wants. In a small town, removing names is not enough.

## Decision
- **Separate consent.** Sharing demand is its own choice, off by default, with a version and dates. The older setting for sharing search text is never converted into it. A request can be saved without it, and then no event is created.
- **Fixed values only.** Events hold categories, price ranges, time windows and needs from fixed lists. They never hold search text, email addresses, exact locations or free text from AI.
- **A person code tied to the consent record.** It is made with a secret key. Withdrawing consent finds and deletes every event with that code, and a new consent gets a new code.
- **Codes that can be used are in a table.** Every event points to its code there. Withdrawing deletes the code, and the database deletes its events and outbox entries with it. It also refuses an event that arrives late, for example from the Go service, so nothing can be saved after the person stopped.
- **A new version when the meaning changes.** Version 1 covered requests and answers. Version 2 also covers finished searches, so everyone who agreed to version 1 must agree again before anything new counts. What they shared under version 1 stays until it is 30 days old, or until they turn sharing on and off.
- **A minimum group size,** set per community: 5 for synthetic communities and 11 for live ones. The server applies it, whatever the screen asks for.
- **Expiry.** Events are deleted after 30 days and totals after 180. Both are settings.
- **Provider content.** Results from Google Places are not stored or used to decide that a gap exists.

## Consequences
- Within the 30 days, someone with full database access could link events that share a code. The code is not anonymous, and access must stay tight.
- A minimum group size does not prove that nobody can be identified. Comparing two totals can reveal a person, so filters are limited and this is tested.
- Totals older than 30 days can't be recalculated from events, so each total keeps the version of the rules that made it.
