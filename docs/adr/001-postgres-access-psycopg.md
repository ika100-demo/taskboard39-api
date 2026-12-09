# ADR-001: Postgres access psycopg

**Status:** Proposed (2026-12-09)

## Context

Spec 002 moves task storage from memory to Postgres, the service's first database. One table and two statements are needed; handlers are synchronous (FastAPI runs them in its thread pool); the slim Dockerfile should not need system libraries.

## Decision

Access Postgres with psycopg 3 and psycopg_pool using plain SQL; the service creates its schema idempotently at startup; tests use a real Postgres via testcontainers

## Consequences

- No ORM: simple, but later schema growth needs migrations (Alembic) to be introduced deliberately.
- `psycopg[binary]` bundles libpq, so the Dockerfile stays unchanged.
- Tests need a real Postgres (testcontainers, or `TEST_DATABASE_URL`); CI runners need Docker.
- The sync API has no client-side deadline for a database that accepts a connection but never answers.
