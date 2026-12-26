# 30. Asking for a business

**Status:** Accepted, December 2026

## Problem
Until now only somebody with access to the server could add a business or its first owner. Owners should be able to ask themselves. But an owner sees the opportunities of the business, writes its offers and manages its team, so nobody may get a business that is not theirs.

## Decision
- **One kind of account.** An owner signs in like everybody else. What they may do still comes from the row in `business_members`, checked with every request ([ADR 12](0012-business-access.md)). There is no second sign-in and no new role.
- **A request gives no rights.** It is a row in its own table. Only its approval adds a member.
- **Being reachable there is the proof.** The admin looks up a public phone number or the address, never one from the request. Instead makes a code, and the admin tells it to whoever answers. The person enters it. Without that step the request can't be approved, and the database refuses it too.
- **The code** has 8 of 30 letters and digits. It fits one request, for 7 days and 5 tries. Tries are counted while the request is locked, so guesses at the same moment don't get extra ones. Only an HMAC of it is saved, and the admin sees it once.
- **An admin still decides.** The code says that the person can be reached there. Whether they own the business is a judgment, and the history of the business names who made it.
- **Nobody checks their own request.** With one admin, that admin needs a second one, or the command on the server.
- **A business with an owner can't be claimed.** Its owner adds people under "Your team". Nor can somebody add a second business with the same name in the area.
- **Several people can ask for the same business.** If the first one blocked the others, anybody could block an owner by asking first. The first approval wins.
- **The admin sets the location of a new business.** The person writes the address as text. The location has to be inside the area.

## The steps
| From | To | Who |
|---|---|---|
| waiting, checking | checking, with a new code | admin |
| checking | confirmed | the person, with the code |
| confirmed | approved | admin |
| waiting, checking, confirmed | rejected, with a reason | admin |
| waiting, checking, confirmed | withdrawn | the person |

The last three are final. An admin sends the version of the request that they saw, so an old page decides nothing.

## At the same time
Each change locks the business, then the person, then the request. Deleting an account uses the same order, so they don't wait for each other forever. Approving two people for one business lets one in and refuses the other. For two new businesses with one name, the area is locked. Sending a request again with the same `request_id` returns the first one.

## Who sees a request
The person, and admins. The role that PostgreSQL uses for the pages of a business ([ADR 22](0022-tenant-rows.md)) has no right to the table at all, so not even a wrong query shows an owner who else asked. For somebody else's request the answer is the same 404 as for none.

A request goes with the account when it is deleted, and 90 days after its end. The history of the business stays.

## Why not another way?
| Instead | Why not |
|---|---|
| Upload a license | We would keep private documents, and an admin can't tell a good copy from a fake one. |
| An email to the address on the website | Instead sends no email yet, and many small businesses have no address of their own. |
| A code by automatic call or letter | It costs money for each one, and there are few requests. |
| Approve without a check | Anybody could take any business. |

## What is not protected
- **Somebody who answers the phone there** and passes the code on, such as an employee. The admin should ask for the owner.
- **An admin who makes a mistake** or gives the code to the person directly. The page says not to, but nothing can stop it.
- **Similar names.** "Joe's Diner" and "Joes Diner" are two names. The admin has to notice.
- **An owner who is gone.** There is no way yet to take a business over from an owner. An admin does it on the server with `business remove-member`.
