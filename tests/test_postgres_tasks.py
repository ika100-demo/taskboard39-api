"""Acceptance tests for spec 002: tasks stored in Postgres."""

from __future__ import annotations

import contextlib
import socket
import time
from typing import Any

import pytest
from docker.errors import NotFound
from fastapi.testclient import TestClient


def _make_app(url: str) -> Any:
    from taskboard39_api.main import create_app

    return create_app({"DATABASE_URL": url})


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port: int = s.getsockname()[1]
    return port


def _closed_url() -> str:
    return f"postgresql://u:p@127.0.0.1:{_free_port()}/db"


def _count_rows(url: str) -> int:
    import psycopg

    with psycopg.connect(url) as conn:
        row = conn.execute("SELECT count(*) FROM tasks").fetchone()
    assert row is not None
    return int(row[0])


def test_task_survives_restart(clean_db: str) -> None:  # AC-002.1
    payload = {"title": "Buy milk", "due_date": "2027-01-15"}
    with TestClient(_make_app(clean_db)) as first:
        created = first.post("/tasks", json=payload)
        assert created.status_code == 201
        task = created.json()
    with TestClient(_make_app(clean_db)) as second:
        listed = second.get("/tasks")
    assert listed.status_code == 200
    assert listed.json() == [task]
    assert task["title"] == "Buy milk"
    assert task["due_date"] == "2027-01-15"


def test_task_is_shared_between_two_instances(clean_db: str) -> None:  # AC-002.2
    with TestClient(_make_app(clean_db)) as one, TestClient(_make_app(clean_db)) as two:
        created = one.post("/tasks", json={"title": "Shared"})
        assert created.status_code == 201
        listed = two.get("/tasks")
        assert listed.status_code == 200
        assert listed.json() == [created.json()]


def test_empty_database_lists_nothing(clean_db: str) -> None:  # AC-002.3
    with TestClient(_make_app(clean_db)) as c:
        response = c.get("/tasks")
    assert response.status_code == 200
    assert response.json() == []


def test_create_returns_contract_fields(clean_db: str) -> None:  # AC-002.4
    with TestClient(_make_app(clean_db)) as c:
        with_date = c.post("/tasks", json={"title": "  Buy milk  ", "due_date": "2027-01-15"})
        without = c.post("/tasks", json={"title": "Call Bob"})
    assert with_date.status_code == 201
    body = with_date.json()
    assert isinstance(body["id"], str)
    assert body["id"] != ""
    assert body["title"] == "Buy milk"
    assert body["due_date"] == "2027-01-15"
    assert without.status_code == 201
    assert without.json()["due_date"] is None


def test_equal_content_gets_distinct_ids(clean_db: str) -> None:  # AC-002.4
    payload = {"title": "Water plants", "due_date": "2027-03-01"}
    with TestClient(_make_app(clean_db)) as c:
        first = c.post("/tasks", json=payload).json()
        second = c.post("/tasks", json=payload).json()
        listed = c.get("/tasks").json()
    assert first["id"] != second["id"]
    assert [t["id"] for t in listed] == [first["id"], second["id"]]


def test_list_is_in_creation_order_even_in_a_burst(clean_db: str) -> None:  # AC-002.4
    import psycopg

    with TestClient(_make_app(clean_db)) as c:
        created = [c.post("/tasks", json={"title": f"Task {i}"}).json() for i in range(30)]
        # make created_at run opposite to creation order: only the sequence gives the order
        with psycopg.connect(clean_db, autocommit=True) as conn:
            conn.execute("UPDATE tasks SET created_at = now() - seq * interval '1 second'")
        listed = c.get("/tasks")
    assert listed.status_code == 200
    assert listed.json() == created


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        ({}, "title"),
        ({"title": 42}, "title"),
        ({"title": True}, "title"),
        ({"title": None}, "title"),
        ({"title": ""}, "title"),
        ({"title": "   "}, "title"),
        ({"title": "x" * 201}, "title"),
        ({"title": "ok", "due_date": "15.01.2027"}, "due_date"),
        ({"title": "ok", "due_date": "2027-02-30"}, "due_date"),
        ({"title": "ok", "due_date": 42}, "due_date"),
        ({"title": "ok", "due_date": ""}, "due_date"),
    ],
)
def test_invalid_input_is_rejected_and_not_stored(  # AC-002.5
    clean_db: str, payload: dict[str, Any], field: str
) -> None:
    with TestClient(_make_app(clean_db)) as c:
        response = c.post("/tasks", json=payload)
        assert response.status_code == 422
        assert ["body", field] in [e["loc"] for e in response.json()["detail"]]
        assert c.get("/tasks").json() == []
    assert _count_rows(clean_db) == 0


def test_unreachable_database_answers_503(clean_db: str) -> None:  # AC-002.6
    del clean_db
    with TestClient(_make_app(_closed_url())) as c:
        listed = c.get("/tasks")
        created = c.post("/tasks", json={"title": "Lost"})
        assert listed.status_code == 503
        assert listed.json() == {"detail": "Database unavailable"}
        assert created.status_code == 503
        assert created.json() == {"detail": "Database unavailable"}
        assert c.get("/ready").status_code == 503
        assert c.get("/health").status_code == 200


def test_each_unreachable_request_is_answered_within_5_seconds(  # AC-002.6
    clean_db: str,
) -> None:
    del clean_db
    with TestClient(_make_app(_closed_url())) as c:
        for send in (lambda: c.get("/tasks"), lambda: c.post("/tasks", json={"title": "x"})):
            started = time.monotonic()
            response = send()
            assert time.monotonic() - started < 5
            assert response.status_code == 503


def test_ready_body_when_unreachable(clean_db: str) -> None:  # AC-002.6
    del clean_db
    with TestClient(_make_app(_closed_url())) as c:
        response = c.get("/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "not ready"}


def _postgres_container(port: int | None = None) -> Any:
    try:
        from testcontainers.community.postgres import PostgresContainer
    except ImportError:  # older testcontainers
        from testcontainers.postgres import PostgresContainer  # type: ignore[no-redef]

    container = PostgresContainer("postgres:16-alpine", username="u", password="p", dbname="db")
    if port is not None:
        container.with_bind_ports(5432, port)
    return container


def test_database_stopped_under_running_app_answers_503(clean_db: str) -> None:  # AC-002.6
    del clean_db
    # the test stops the container itself: its removal on exit may find it gone
    with contextlib.suppress(NotFound), _postgres_container() as container:
        url = container.get_connection_url(driver=None)
        with TestClient(_make_app(url)) as c:
            assert c.post("/tasks", json={"title": "Before"}).status_code == 201
            assert c.get("/ready").status_code == 200
            container.stop()
            for send in (lambda: c.get("/tasks"), lambda: c.post("/tasks", json={"title": "x"})):
                started = time.monotonic()
                response = send()
                assert time.monotonic() - started < 5
                assert response.status_code == 503
                assert response.json() == {"detail": "Database unavailable"}
            assert c.get("/ready").status_code == 503
            assert c.get("/health").status_code == 200


def test_database_back_again_recovers_without_restart(pg_url: str) -> None:  # AC-002.7
    del pg_url
    import psycopg

    # the free port can be taken between probing and binding: retry with a new port
    last_error: Exception | None = None
    for _ in range(3):
        port = _free_port()
        url = f"postgresql://u:p@127.0.0.1:{port}/db"
        with TestClient(_make_app(url)) as c:
            assert c.get("/tasks").status_code == 503
            assert c.get("/ready").status_code == 503
            # AC-002.6: a POST while the database is down creates no task
            assert c.post("/tasks", json={"title": "Lost"}).status_code == 503
            container = _postgres_container(port)
            try:
                container.start()
            except Exception as error:  # bind failure: port taken
                last_error = error
                continue
            try:
                # requests also make the pool try again; poll up to 10 s
                deadline = time.monotonic() + 10
                while time.monotonic() < deadline:
                    c.get("/tasks")
                    if c.get("/ready").status_code == 200:
                        break
                    time.sleep(0.5)
                assert c.get("/ready").status_code == 200
                assert c.get("/tasks").status_code == 200
                created = c.post("/tasks", json={"title": "Back again"})
                assert created.status_code == 201
                # AC-002.6: only "Back again" exists, the POST during the outage left no task
                listed = c.get("/tasks")
                assert listed.status_code == 200
                assert [t["title"] for t in listed.json()] == ["Back again"]
                with psycopg.connect(url) as conn:
                    row = conn.execute("SELECT to_regclass('tasks')").fetchone()
                assert row is not None
                assert row[0] is not None
                return
            finally:
                container.stop()
    raise AssertionError(f"could not start a database on a free port: {last_error}")
