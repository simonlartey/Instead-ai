# 15. Let owners manage their team, and always keep one owner

**Status:** Accepted, December 2026

## Problem
Until now, only a command could say who works on a business. Owners should do it themselves. This is where rights are given away, so a mistake is worse than in the catalog: a business without an owner is stuck, and somebody who was removed may not come back by themselves.

## Decision
- **Only owners,** with their own permission, `manage_team`. A manager can't make themselves an owner.
- **An owner always stays.** The last one can't leave and can't get another role.
- **The right is checked twice.** Once before the route, as in [ADR 12](0012-business-access.md), and again after the lock of the business from [ADR 14](0014-catalog-changes.md). While somebody waits for the lock, another owner may have removed them.
- **A change names the role that was seen.** If it is another one by now, the answer is 409. Asking for the role that somebody already has is fine, so a repeated request does no harm.
- **Each change is recorded** in `business_changes`, in the same transaction, with who did it and the role before and after.
- **Only people who have an account.** They sign in once, then an owner adds their email.

## What can an owner find out?
Adding an email tells if it has an account. The answer is the same for an unknown email and for an account that may not be added, the name of the person is never shown, and an owner can try at most 20 an hour. Invitations that a person accepts would tell nothing, but need email, which Instead doesn't send.

## How do we know?
The tests send requests at the same moment, each with its own database connection:

| At the same time | Result |
|---|---|
| Two owners remove each other | 1 succeeds, the other gets 404, 1 owner stays |
| All 4 owners leave | 3 succeed, 1 gets 409, 1 owner stays |
| The same person is added 8 times | 1 member and 1 record |

Each role, and people of another business, are tried on each route.

## Consequences
- The database itself does not require an owner. The rule is in `app/businesses/team.py`, and only the commands go around it. They are for the people who run Instead, and help if the only owner loses their account.
- A person is added without being asked. They only gain access by it. Managers and staff can't leave by themselves and have to ask an owner.
- The record keeps the ID of a person, not the email.
