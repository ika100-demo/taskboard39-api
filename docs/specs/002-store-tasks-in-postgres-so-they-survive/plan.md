---
spec_id: 002-store-tasks-in-postgres-so-they-survive
shape: service-python
spec_hash: cc2f9cf48357
summary: Postgres-backed task store (psycopg 3 + pool) behind get_task_store, 503 on database outage, DB-aware /ready
tasks:
  - id: t1
    title: Add psycopg, psycopg-pool and testcontainers dependencies
    files: [pyproject.toml, uv.lock]
    covers: []
    parallel_safe: true
    depends_on: []
    done: true
  - id: t2
    title: Add PostgresTaskStore with idempotent schema, timeouts and error mapping
    files: [src/taskboard39_api/tasks/pg_store.py, src/taskboard39_api/tasks/store.py, tests/test_pg_store_internals.py]
    covers: [AC-002.1, AC-002.2, AC-002.3, AC-002.4, AC-002.6, AC-002.7]
    parallel_safe: true
    depends_on: [t1]
    done: true
  - id: t3
    title: Wire the store into the app (create_app, lifespan, 503 handler, DB-aware /ready)
    files: [src/taskboard39_api/main.py, src/taskboard39_api/tasks/store.py, src/taskboard39_api/tasks/router.py, src/taskboard39_api/tasks/__init__.py, tests/test_health.py, tests/test_task_store.py, docs/env-vars.md]
    covers: [AC-002.1, AC-002.2, AC-002.3, AC-002.4, AC-002.5, AC-002.6, AC-002.7]
    parallel_safe: true
    depends_on: [t2]
    done: true
---

# Plan — 002 Store tasks in Postgres so they survive restarts and are shared by every instance

Contract, module layout, schema and the test fixtures the acceptance tests provide: [design.md](design.md). No gitops change: the system plan wires `uses: [postgres]` (`DATABASE_URL`) for this component, and port and probe paths stay the same. The existing smoke tests stay unchanged (the write smokes remain dev-only).

## t1 — Add psycopg, psycopg-pool and testcontainers dependencies

**Files:** pyproject.toml, uv.lock
**Covers:** none (packages only)
**Goal:** the packages the later tasks and the acceptance tests import are installed and locked.

**Implementation notes:**
- `[project] dependencies`: add `psycopg[binary]>=3.2` and `psycopg-pool>=3.2` (3.2 brings `ConnectionPool(check=...)`).
- `[project.optional-dependencies] dev`: add `testcontainers[postgres]>=4.8`.
- Regenerate `uv.lock` inside the devbox environment (`uv lock`; never `uv add`/`pip`), then `devbox shell` syncs it.
- `devbox run audit` must stay clean; a finding goes through `deps-findings`, not an ignore.

**Done when:** `devbox run quality` and `devbox run audit` are green and `python -c "import psycopg, psycopg_pool, testcontainers.postgres"` works in the devbox env.

## t2 — Add PostgresTaskStore with idempotent schema, timeouts and error mapping

**Files:** src/taskboard39_api/tasks/pg_store.py, src/taskboard39_api/tasks/store.py, tests/test_pg_store_internals.py
**Covers:** AC-002.1, AC-002.2, AC-002.3, AC-002.4, AC-002.6, AC-002.7
**Goal:** a store that keeps tasks in Postgres with the behaviour of design.md, usable on its own; the app does not use it yet.

**Implementation notes:**
- `store.py`: add `StoreUnavailableError(Exception)` and the `TaskRepository` Protocol (`add`, `list`, `ping`); give the in-memory `TaskStore` a `ping() -> bool` returning `True`. Leave `_store` and `get_task_store()` untouched here (t3 changes them), so the running app and the existing tests keep working.
- `pg_store.py`: `PostgresTaskStore(conninfo)` builds the pool closed with exactly the parameters in design.md "Pool parameters"; `open()` = `pool.open(wait=False)` + `try_ensure_schema()`; `close()` closes the pool.
- Schema: the SQL of design.md "Data", in one transaction after `SELECT pg_advisory_xact_lock(3900200201)`. A `threading.Lock`-guarded `_schema_ready` flag; `add`/`list` ensure the schema first while it is `False`; on `psycopg.errors.UndefinedTable` reset the flag, ensure, retry the statement once.
- `add`: `uuid.uuid4().hex` id, the INSERT ... RETURNING of design.md, build `Task` from the row. `list`: the SELECT ordered by `seq`.
- Error mapping in one helper/context manager: `psycopg.OperationalError`, `psycopg.InterfaceError`, `psycopg_pool.PoolTimeout`, `psycopg_pool.PoolClosed` -> `raise StoreUnavailableError from exc`; log `database_unavailable` (structlog, warning, `error_type=type(exc).__name__`), never the conninfo.
- `ping()`: `pool.connection(timeout=2.0)` + `SELECT 1`; any exception -> `False`, never raises.
- `try_ensure_schema()`: returns `False` and logs `database_unavailable_at_startup` instead of raising.
- `tests/test_pg_store_internals.py` (unit, uses the `pg_url`/`clean_db` fixtures of design.md): order by `seq` for rapid inserts, distinct ids for equal input, schema created twice without error, table recreated after `DROP TABLE` under an open store, closed-port conninfo -> `StoreUnavailableError` from `add`/`list` within 5 s and `ping() is False`, `try_ensure_schema()` returns `False` there.
- mypy strict: annotate everything; psycopg ships types.

**Done when:** `tests/test_pg_store_internals.py` passes, all existing tests still pass, and `devbox run quality` is green. The acceptance tests of spec 002 still fail (the app is not wired yet).

## t3 — Wire the store into the app (create_app, lifespan, 503 handler, DB-aware /ready)

**Files:** src/taskboard39_api/main.py, src/taskboard39_api/tasks/store.py, src/taskboard39_api/tasks/router.py, src/taskboard39_api/tasks/__init__.py, tests/test_health.py, tests/test_task_store.py, docs/env-vars.md
**Covers:** AC-002.1, AC-002.2, AC-002.3, AC-002.4, AC-002.5, AC-002.6, AC-002.7
**Goal:** the served API stores tasks in Postgres, answers 503 while the database is down, and reports readiness from the database, per the contract in design.md.

**Implementation notes:**
- `store.py`: add `UnconfiguredTaskStore` (`add`/`list` raise `StoreUnavailableError`, `ping()` -> `False`); replace the module-level `_store` and `get_task_store()` by `get_task_store(request: Request) -> TaskRepository` returning `request.app.state.task_store`.
- `main.py`: `create_app(environ: Mapping[str, str] | None = None) -> FastAPI`; picks `PostgresTaskStore(url)` when `DATABASE_URL` is set and non-empty, else `UnconfiguredTaskStore` plus a `database_url_missing` error log; stores it on `app.state.task_store`. Keep logging/tracing setup at module level (once per process); middleware, instrumentation, router and the existing routes move into the factory unchanged. `app = create_app()` at module level.
- Lifespan (`contextlib.asynccontextmanager`): `open()` the store if it has one (run the blocking call via `anyio.to_thread.run_sync`), `close()` on shutdown. Startup never fails because of the database.
- `@app.exception_handler(StoreUnavailableError)` -> `JSONResponse(status_code=503, content={"detail": "Database unavailable"})`.
- `/ready`: takes `store: Annotated[TaskRepository, Depends(get_task_store)]`; `200 {"status": "ready"}` when `store.ping()`, else `JSONResponse(503, {"status": "not ready"})`. `/health`, `/ping`, `/metrics` unchanged.
- `router.py`: annotate the dependency as `TaskRepository`; no behaviour change. `__init__.py`: also export `TaskRepository`, `StoreUnavailableError`, `PostgresTaskStore`, `UnconfiguredTaskStore`.
- `tests/test_health.py`: the ready test overrides `get_task_store` with `TaskStore()` and expects `200 {"status": "ready"}`; add one for the unconfigured app (`create_app({})`) expecting `503 {"status": "not ready"}` while `/health` stays 200.
- `tests/test_task_store.py`: replace `test_get_task_store_is_singleton` (no module-level store any more) with a test that `get_task_store` returns `app.state.task_store` of the request's app; add `ping()` of `TaskStore`.
- `docs/env-vars.md`: a "Database" section with the `DATABASE_URL` row from design.md "Configuration".

**Done when:** the acceptance tests for AC-002.1 to AC-002.7 pass, the spec-001 acceptance tests (`tests/test_tasks.py`) and the contract check still pass, and `devbox run ci` is green.
