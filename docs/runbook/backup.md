# Make a backup

Set up [which copy you mean](README.md#first-say-which-copy-you-mean) first. The app can go on while this runs.

```bash
BACKUP="$HOME/Instead-backups/$(date +%F-%H%M%S)"
mkdir -p "$BACKUP"
chmod 700 "$BACKUP"
docker compose exec -T postgres pg_dumpall -U instead --roles-only --no-role-passwords > "$BACKUP/roles.sql"
docker compose exec -T postgres pg_dump -U instead --format=custom instead > "$BACKUP/instead.dump"
```

The first file has the names of the database roles, without passwords. The second one has everything else.

## See that it worked

This reads the whole file and has to end without an error:

```bash
docker compose exec -T postgres pg_restore --file=/dev/null < "$BACKUP/instead.dump"
ls -lh "$BACKUP"
```

A backup that was never restored is only a hope. [Restore it](restore.md) into a second database now and then. The first three steps there change nothing in the real one.

## Good to know

- It has email addresses and everything that people wrote. Keep it as safe as the database, and never put it into Git.
- **Delete backups after 30 days.** People who delete their account are promised that old copies end too.
- Redis is not part of it. It has only chats of the last two hours, counts for limits, IDs of events, and the list of deleted accounts, which the database has too.
- The settings in `.env` are not part of it either. Without `DEMAND_CODE_KEY`, events can't be found when somebody stops sharing. Keep a copy of the settings somewhere else that is safe.
