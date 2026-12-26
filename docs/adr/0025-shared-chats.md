# 25. Chats in Redis, without anything from Google

**Status:** Accepted, December 2026. Follows [ADR 24](0024-shared-limits.md).

## Problem
A chat about a search lived in the memory of one process. A restart ended all chats, and a second process would have answered "not found" to half of the follow-ups. This was the last reason why the app had to run as one process.

## Decision
**The chat is in Redis for two hours after it was last used,** as before in memory: what the person wrote, what was understood, the filters and the chosen location.

**What came from Google is not.** Its terms allow only place IDs to be kept, and Redis writes to a disk. So the places, the point of a named place, and our answers, which name places, stay in the memory of the process that found them.

- Each change gives the chat a new version. A process uses its places only if they have the version in Redis.
- Otherwise it looks the places up again, with the same words and filters. This is one more search with Google.
- Only the owner finds a chat, because the key holds the number of the account.

**When Redis stops,** a chat goes on in the process that has it. In another one it is not found, and the person searches again. New searches always work.

**The app now runs as many processes as `WEB_CONCURRENCY` says.** The default stays 1. The demo uses 2. `/metrics` adds up the numbers of all of them.

## Alternatives
- **Save everything in Redis.** Fewer searches, but against Google's terms.
- **PostgreSQL.** It would keep a chat longer than needed, in every backup.
- **Always send a person to the same process.** Gunicorn can't, and a restart would still end the chat.

## The price
- With 2 processes about half of the follow-ups need one more search with Google. With one process only a restart does. More processes help when many people use the app at once, so raise the number then and not before.
- The places can differ a little, if Google answers differently the second time.
- After another process took over, the assistant sees what the person wrote and the places, but not its own earlier words.
- Two follow-ups for one chat at the same moment: the last one wins, as before.
- Redis appends to a file on its disk, so a deleted chat is in this file until Redis writes it anew. The [daily worker](0026-daily-work.md) asks for that each night.
