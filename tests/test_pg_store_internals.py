"""Unit tests of PostgresTaskStore internals (spec 002)."""

import time
from collections.abc import Iterator

import psycopg
import pytest

from taskboard39_api.tasks.models import TaskCreate
from taskboard39_api.tasks.pg_store import PostgresTaskStore
from taskboard39_api.tasks.store import StoreUnavailableError

CLOSED_PORT_URL = "postgresql://u:p@127.0.0.1:1/db"


@pytest.fixture()
def store(clean_db: str) -> Iterator[PostgresTaskStore]:
    s = PostgresTaskStore(clean_db)
    s.open()
    try:
        yield s
    finally:
        s.close()


def test_list_in_creation_order(store: PostgresTaskStore) -> None:
    titles = [f"t{i}" for i in range(20)]
    for title in titles:
        store.add(TaskCreate(title=title))
    assert [t.title for t in store.list()] == titles


def test_distinct_ids_for_equal_input(store: PostgresTaskStore) -> None:
    a = store.add(TaskCreate(title="same"))
    b = store.add(TaskCreate(title="same"))
    assert a.id != b.id


def test_schema_created_twice(clean_db: str) -> None:
    first = PostgresTaskStore(clean_db)
    second = PostgresTaskStore(clean_db)
    first.open()
    second.open()
    try:
        assert first.try_ensure_schema() is True
        assert second.try_ensure_schema() is True
    finally:
        first.close()
        second.close()


def test_table_recreated_after_drop(store: PostgresTaskStore, clean_db: str) -> None:
    store.add(TaskCreate(title="before"))
    with psycopg.connect(clean_db, autocommit=True) as conn:
        conn.execute("DROP TABLE tasks")
    assert store.list() == []
    assert store.add(TaskCreate(title="after")).title == "after"


def test_unreachable_database() -> None:
    s = PostgresTaskStore(CLOSED_PORT_URL)
    s.open()
    try:
        assert s.try_ensure_schema() is False
        start = time.monotonic()
        with pytest.raises(StoreUnavailableError):
            s.add(TaskCreate(title="x"))
        with pytest.raises(StoreUnavailableError):
            s.list()
        assert time.monotonic() - start < 5.0 * 2
        assert s.ping() is False
    finally:
        s.close()
