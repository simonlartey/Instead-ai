# 4. Use PostgreSQL everywhere

**Status:** Accepted, December 2026

## Problem
Local work used SQLite and production used PostgreSQL. Relaying events in parallel, grouping by meaning and map queries need PostgreSQL features that SQLite lacks.

## Decision
Use PostgreSQL 16 for local work, tests and production. It runs in a container locally. Existing SQLite files are never changed or deleted. Only `import-sqlite` reads one, when someone runs it.

## Consequences
- One database to test, and fewer surprises after release.
- Local work needs a container tool.
