# Deployment

The current version has not run on a public server yet. These are the steps for the first time.

The included `Procfile` is compatible with Heroku-style deployments:

```procfile
release: flask --app run.py db upgrade
web: gunicorn run:app --threads 8 --timeout 60
```

It runs one process. For more, set `WEB_CONCURRENCY` and `REDIS_URL`, so that they share the request limits and chats ([ADR 25](adr/0025-shared-chats.md)).

The release process applies database migrations before the web process starts.

## Production requirements

Before deploying, configure at minimum:

- a strong `SECRET_KEY`, for example from `python -c "import secrets; print(secrets.token_hex(32))"`;
- a different `DEMAND_CODE_KEY`, made the same way. Keep it, because it finds what someone shared when they stop sharing;
- `DATABASE_URL` for PostgreSQL;
- live provider credentials when live providers are enabled;
- Google OAuth credentials when authentication is enabled;
- administrative access settings;
- `FLASK_ENV=production`, if the app is not started from the `Procfile`.

## Deployment verification

After deployment:

1. confirm migrations completed successfully;
2. verify the landing page and authentication flow;
3. test an initial search;
4. test an existing-result question;
5. test a conversational refinement;
6. test a conversational new search;
7. verify map and place-photo behavior;
8. verify student-deal authorization and moderation where enabled;
9. review application logs for provider or migration errors.

## Security rules

- Never commit `.env`, API keys, OAuth secrets, database credentials, or private tokens.
- Use a strong random `SECRET_KEY` in production.
- Keep production database credentials restricted to the application environment.
- Validate all client input and external-provider output.
- Avoid logging full conversation content, secrets, precise personal data, or unnecessary identifiers.
- Keep OAuth callback validation enabled.
- Use HTTPS in production.
- Do not enable `OAUTHLIB_INSECURE_TRANSPORT` outside local development.
- Rotate credentials immediately if they are exposed.
- Review dependency updates and provider SDK changes before deployment.
- Treat moderation endpoints as privileged operations and verify authorization in tests.

## When something is wrong

[The runbook](runbook/README.md) has one page for each problem: a stopped service, waiting work, a lost disk, a leaked secret. It also says how to make a backup and restore it.
