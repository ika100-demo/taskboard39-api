"""Postgres-backed task store."""

import builtins
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, LiteralString

import psycopg
import psycopg.errors
import psycopg_pool
import structlog

from taskboard39_api.tasks.models import Task, TaskCreate
from taskboard39_api.tasks.store import StoreUnavailableError

logger = structlog.get_logger()

_SCHEMA_LOCK_KEY = 3900200201

_CREATE_TABLE: LiteralString = """
CREATE TABLE IF NOT EXISTS tasks (
    seq      BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id       TEXT        NOT NULL UNIQUE,
    title    TEXT        NOT NULL CHECK (char_length(title) BETWEEN 1 AND 200),
    due_date DATE        NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
)
"""

_INSERT: LiteralString = (
    "INSERT INTO tasks (id, title, due_date) VALUES (%s, %s, %s) RETURNING id, title, due_date"
)
_SELECT: LiteralString = "SELECT id, title, due_date FROM tasks ORDER BY seq"

_UNAVAILABLE = (
    psycopg.OperationalError,
    psycopg.InterfaceError,
    psycopg_pool.PoolTimeout,
    psycopg_pool.PoolClosed,
)


@contextmanager
def _map_unavailable() -> Iterator[None]:
    try:
        yield
    except _UNAVAILABLE as exc:
        logger.warning("database_unavailable", error_type=type(exc).__name__)
        raise StoreUnavailableError from exc


class PostgresTaskStore:
    def __init__(self, conninfo: str) -> None:
        self._pool: psycopg_pool.ConnectionPool[Any] = psycopg_pool.ConnectionPool(
            conninfo,
            min_size=1,
            max_size=10,
            timeout=3.0,
            open=False,
            check=psycopg_pool.ConnectionPool.check_connection,
            kwargs={
                "connect_timeout": 3,
                "options": "-c statement_timeout=3000",
                "application_name": "taskboard39-api",
            },
        )
        self._schema_ready = False
        self._schema_lock = threading.Lock()

    def open(self) -> None:
        self._pool.open(wait=False)
        self.try_ensure_schema()

    def close(self) -> None:
        self._pool.close()

    def try_ensure_schema(self) -> bool:
        try:
            self._ensure_schema()
        except _UNAVAILABLE as exc:
            logger.warning("database_unavailable_at_startup", error_type=type(exc).__name__)
            return False
        return True

    def _ensure_schema(self) -> None:
        with self._schema_lock:
            with self._pool.connection() as conn, conn.transaction():
                conn.execute("SELECT pg_advisory_xact_lock(%s)", (_SCHEMA_LOCK_KEY,))
                conn.execute(_CREATE_TABLE)
            self._schema_ready = True

    def _prepare(self) -> None:
        if not self._schema_ready:
            self._ensure_schema()

    def _run(
        self, sql: LiteralString, params: tuple[Any, ...] = ()
    ) -> builtins.list[tuple[Any, ...]]:
        with self._pool.connection() as conn:
            conn.autocommit = True
            rows: builtins.list[tuple[Any, ...]] = conn.execute(sql, params).fetchall()
            return rows

    def _execute(
        self, sql: LiteralString, params: tuple[Any, ...] = ()
    ) -> builtins.list[tuple[Any, ...]]:
        with _map_unavailable():
            self._prepare()
            try:
                return self._run(sql, params)
            except psycopg.errors.UndefinedTable:
                self._schema_ready = False
                self._prepare()
                return self._run(sql, params)

    def add(self, data: TaskCreate) -> Task:
        rows = self._execute(_INSERT, (uuid.uuid4().hex, data.title, data.due_date))
        task_id, title, due_date = rows[0]
        return Task(id=task_id, title=title, due_date=due_date)

    def list(self) -> builtins.list[Task]:
        rows = self._execute(_SELECT)
        return [Task(id=r[0], title=r[1], due_date=r[2]) for r in rows]

    def ping(self) -> bool:
        try:
            with self._pool.connection(timeout=2.0) as conn:
                conn.execute("SELECT 1")
        except Exception:
            return False
        return True
