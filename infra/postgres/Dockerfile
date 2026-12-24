# The base is pinned. The PostgreSQL package site keeps only current
# versions, so the two extensions are pinned to their major version.
FROM postgres:16.16-trixie@sha256:8c56a5f8982cf54400049fdfa1887ac6c3894f9a3c2e1c96646a69a7b9751084

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        postgresql-16-pgvector \
        postgresql-16-postgis-3 \
    && rm -rf /var/lib/apt/lists/*
