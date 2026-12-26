# Restore a backup

Set up [which copy you mean](README.md#first-say-which-copy-you-mean) first. The backup goes into a new database beside the old one, and then they change names. **Nothing is overwritten,** so you can always go back.

Name the folder of the newest [backup](backup.md):

```bash
BACKUP="$(ls -d "$HOME"/Instead-backups/20* | tail -n 1)"
echo "$BACKUP"
```

## 1. Only if the disk was lost: start an empty server

```bash
docker compose up --no-deps --detach --wait postgres
```

## 2. Put it into a new database

The first command says "already exists" for each role that is there. That is fine.

```bash
docker compose exec -T postgres psql -U instead -q postgres < "$BACKUP/roles.sql" || true
docker compose exec -T postgres createdb -U instead instead_restored
docker compose exec -T postgres pg_restore -U instead --exit-on-error --dbname=instead_restored < "$BACKUP/instead.dump"
```

## 3. Look at it

```bash
docker compose exec -T postgres psql -U instead instead_restored -c "SELECT (SELECT count(*) FROM users) AS accounts, (SELECT max(created_at) FROM users) AS newest, (SELECT version_num FROM alembic_version) AS version"
```

If this was only a try, stop here and delete the copy with `docker compose exec postgres dropdb -U instead instead_restored`.

## 4. Stop what uses the database

```bash demo
docker compose stop web events events-relay worker messenger daily
```

In your own copy, also stop `python run.py`:

```bash own
docker compose stop events events-relay worker messenger daily needs
```

## 5. Change the names

The first line gives new accounts numbers that were never used. Otherwise somebody who signed up after the backup could end up in the account of somebody else, because their browser still has the old number.

```bash
docker compose exec -T postgres psql -U instead instead_restored -c "SELECT setval('users_id_seq', (SELECT last_value FROM users_id_seq) + 100000)"
docker compose exec -T postgres psql -U instead postgres -c "ALTER DATABASE instead RENAME TO \"instead_before_$(date +%F_%H%M%S)\"" -c "ALTER DATABASE instead_restored RENAME TO instead"
```

## 6. Set the passwords of the workers

Only needed after step 1. A backup has no passwords. Demo:

```bash demo
docker compose run --rm migrate
```

Your own copy asks for each password. For the containers it is `local-only`:

```bash own
flask events set-up-role
flask demand set-up-role
flask messages set-up-role
flask needs set-up-role
```

## 7. Start again, and delete who had left

```bash demo
docker compose up --no-deps --detach --wait web events events-relay worker messenger daily
```

```bash own
docker compose up --no-deps --detach --wait events events-relay worker messenger daily needs
```

Accounts that were deleted after the backup are in it again. Redis still knows them. This deletes them, and so does the first request to the web app:

```bash
flask accounts delete-again
```

If Redis was lost together with the database, nobody knows any more who left after the backup.

## See that it worked

`flask demand check` has to say that all totals are equal. If it does not, events that were on their way are missing in a total, and `--fix` counts them:

```bash
flask demand check --fix
```

Then sign in and look at a page. Everything since the backup is lost. The old database is still there under its new name. Delete it only when you are sure, because it also has accounts that people deleted.
