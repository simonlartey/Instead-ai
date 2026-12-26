# Threat model

What Instead protects, from whom, and where the protection ends.

## What is worth protecting

| What | Why |
| --- | --- |
| What people ask for, and where | It can show health, money or habits |
| Accounts and sign-ins | Whoever has one can act as that person |
| Drafts, notes and results of a shop | A rival must not see them |
| Places of a limited offer | A shop prepares for exactly that many people |
| Keys for Google and the AI provider | They cost money |

## Who could do harm, and what stops them

| Who and how | What stops them | What is left |
| --- | --- | --- |
| **A visitor** reads or changes what belongs to others by guessing an id | Each query looks for the id and the owner together. The answer is 404, so nobody learns that it exists | Each new route has to do this. Tests try the routes of shops with another owner |
| **An owner** looks into another shop | Roles are checked on each request, and PostgreSQL shows a shop's request only that shop's rows ([ADR 22](adr/0022-tenant-rows.md)) | The catalog, which everybody may see, is protected only by the code |
| **An owner** learns who asked for something | Shops see only counts, and none below a smallest number of people ([ADR 5](adr/0005-consent-and-privacy.md)) | Somebody who already knows a lot about a person might still guess |
| **Somebody writes code** into a tip, a deal or an offer | Text is never put into a page as code, and the security headers stop scripts from elsewhere ([ADR 28](adr/0028-security-headers.md)) | The dashboard is less strict when Google's map is on |
| **Another website** sends requests for a signed-in person | The cookie is not sent along (`SameSite`), and the API takes only JSON | |
| **A program** sends very many requests | Limits for each person or address, shared by all processes, also when Redis stops ([ADR 24](adr/0024-shared-limits.md)). At most 64 KB each | An attack from many addresses. That needs protection in front of the app |
| **A guest** uses a code twice, or takes many places | A code works once, is saved only as a hash, and a person can have one place ([ADR 19](adr/0019-claims.md), [ADR 20](adr/0020-redemption.md)) | Somebody with several accounts |
| **Somebody with a stolen backup** | Nothing inside the app. The runbook makes a folder that only its owner can open, and says to delete backups after 30 days | Backups are not encrypted by Instead |
| **Somebody who breaks into a worker** | Each worker has its own database role with few rights | The daily worker signs in like the app, because it has to delete from many tables |
| **Us, by mistake** | A demo has a mark in its database and refuses to start with real data, and tests refuse a database without "test" in its name | A command typed into the wrong window |

## After somebody deletes their account
The person is removed from every table. A place of an offer that was used stays, without the person. Three ways could bring the data back, and each is closed: a late event is refused, a message that waits is dropped, and a restored backup is cleaned with the list of deleted accounts. It is kept in Redis too, because the newest deletions are missing in a backup ([ADR 27](adr/0027-delete-account.md)). If PostgreSQL and Redis are both lost at once, deletions since the last backup are not known any more.

## Not looked at
- The security of the server, its network and its secrets, because there is no server yet.
- What Google and the AI provider do with a search that is sent to them.
- A person with full access to the database.
- An outside review. All of this was checked by the people who built it.
