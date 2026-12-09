# Architecture decision records

| ADR | Decision |
|---|---|
| [001](001-postgres-access-psycopg.md) | Access Postgres with psycopg 3 and psycopg_pool using plain SQL; the service creates its schema idempotently at startup; tests use a real Postgres via testcontainers |
