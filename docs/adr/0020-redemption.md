# 20. Take a code at the counter once

**Status:** Accepted, December 2026

## Problem
Somebody comes to the counter and says that they have a place. The staff must know that it is true, and that nobody used it before. They don't need to know who the person is.

## Decision
- **A code with 8 letters and digits,** such as `K7QF-29MX`. It is made by a secure random generator, and leaves out signs that look the same (0 and O, 1 and I). It can be read aloud and typed, so no camera is needed.
- **Only a hash is saved.** It is made with the secret key of the server and the number of the business. A copy of the database alone gives no codes, although they are short.
- **Opening the code makes a new one.** We can't show the old one again, because we don't have it. The old one stops working at once, so an old picture of it is worth nothing.
- **The code of another business looks like a wrong one.** Its hash is different, so it is never found. The answer is the same as for a code that somebody made up.
- **Taking a code locks the offer,** as all changes of claims do ([ADR 19](0019-claims.md)). The claim becomes "redeemed" and a row says who of the business took it and when, in one transaction. The number of the claim is the key of that row, so the database refuses a second one too.
- **Safe to send again.** The same `request_id` gives the same answer after a lost connection. Another request with the same code gets "already used".
- **Each role may take codes.** Staff can do nothing else in the portal. Nobody can take their own code.
- **The staff see the offer, not the person:** its title, details and price.
- **Reasons are given only for a real code.** Whoever has it may know that its time ran out.

## Can somebody guess a code?
There are 30^8, about 656 billion. If all 20 open offers of a business had 1,000 places held, one guess would hit with a chance of 1 in 33 million. Somebody has to work for the business to try at all, and each person has 30 tries a minute.

## How do we know?
| At the same time | Result |
|---|---|
| Two of the staff send one code 8 times | One is told what to hand out, 7 times "already used" |
| The person gives the place back while the code is taken | Exactly one of the two happens |
| The person opens a new code while the old one is taken | The old code is used, or it is wrong. Never both codes. |

## What is not protected
- **A shared code.** Whoever shows it first gets the place. We don't check who it is.
- **Staff who help a friend.** They can take a code without handing anything out. The record says who took it.

## Consequences
- If the secret key is changed, open codes stop working. People open a new one.
- A redemption can't be undone. A mistake is settled at the counter.
- The record goes away with the claim after 180 days.
