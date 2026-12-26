# A secret leaked

Change it first, and find out how it happened later. If it was pushed to GitHub, deleting the file is not enough, because the history still has it.

Make a new value with `python -c "import secrets; print(secrets.token_urlsafe(48))"`, put it into the settings and start the app again.

| Secret | What somebody can do with it | What happens when it changes |
| --- | --- | --- |
| `SECRET_KEY` | Sign in as anybody | Everybody has to sign in again. Change it **at once**. |
| `METRICS_TOKEN` | See how much the app is used | Prometheus needs the new one too |
| `EVENTS_SERVICE_SECRET` | Send wrong measurements | The events service needs the new one too |
| `DEMAND_CODE_KEY` | Together with a copy of the database, find who a record belongs to | **Events from before can't be found any more** when somebody stops sharing or deletes their account. So first delete them, see below. |
| Keys for Google and OpenAI | Use them, and you pay | Make new ones on their pages, and delete the old ones there |
| Password of a database role | Read what that role may read, if they reach the database | Set it with `flask events`, `demand`, `messages` or `needs set-up-role`, and give it to the container |

## Before `DEMAND_CODE_KEY` changes

This deletes the demand records of all people. The totals of earlier days stay, and new records get codes from the new key. **It can't be undone, so [make a backup](backup.md) first.**

```sql
BEGIN;
DELETE FROM demand_person_codes;
COMMIT;
```

Do it with `docker compose exec postgres psql -U instead instead`, while the web app is stopped. Afterwards don't run `flask demand check --fix`, because it would set the totals to a count without the deleted records.
