# 31. Two workspaces with one sign-in

**Status:** Accepted, December 2026

## Problem
The business portal was a link in the menu under the name. Owners had to know that it is there, everybody started in the consumer dashboard, and the portal looked like another product.

## Decision
- **Two workspaces, one account.** Everybody has the personal workspace, at `/dashboard`. People of a business also have the business workspace, at `/business`. The session is the same, so changing between them asks for no second sign-in.
- **Being a member is what counts,** not a kind of account. Somebody who is approved as an owner has the business workspace with the next page they open, and who leaves loses it with the next request.
- **Sign-in leads to the last workspace.** Without one, people of a business start in the business workspace, and everybody else in the personal one. The server decides this from the database. No address in the request can change it, so it can't lead to another site.
- **Using the dashboard as a consumer is no choice.** The personal workspace is remembered only for people who have both. So a consumer who becomes an owner later starts in the business once, and then where they were last.
- **The page says where the person is.** Each workspace sends `PUT /api/v1/me/workspace` when it opens. Opening a page alone changes nothing, because browsers also load pages ahead of time.

## What is remembered
One row for each person in `workspace_choices`: the last business, and if they were in the personal workspace after it. So the way back leads to the same business. It is in the database and not in the browser, so it is the same on each device, and signing out does not lose it.

**The memory gives no rights.** Each request to a business is checked as before ([ADR 12](0012-business-access.md)), and PostgreSQL hides the rows of the others ([ADR 22](0022-tenant-rows.md)). A foreign key to the membership makes sure of two things:

- Nobody can have a business in their row that is not theirs.
- The row goes when the person leaves the business. They then start as if for the first time.

The database role of the business pages has no right to this table. A row can name another business of the same person, and a business has no reason to know it.

## Why not another way?
| Instead | Why not |
|---|---|
| Save it in the browser | It would be lost on another device, and the server could not use it at sign-in. |
| Save it in the session | Signing out clears it, but this is for the next sign-in. |
| A column in `users` | The business pages can read that table, so they could see where else somebody works. |
| Separate accounts for businesses | Two passwords and two sets of rules for one person. |

## Consequences
- With two open tabs, the workspace that was opened last counts.
- If the portal is not built, everybody starts in the dashboard.
- Opening the address of a page while signed out still leads to the start after sign-in, and not to that page.
