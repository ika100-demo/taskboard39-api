"""Shared pytest fixtures."""

from __future__ import annotations

import os
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from taskboard39_api.main import app


@pytest.fixture()
def task_client() -> Iterator[TestClient]:
    """A TestClient whose app uses a fresh, empty TaskStore (spec 001)."""
    from taskboard39_api.tasks import TaskStore, get_task_store

    store = TaskStore()
    app.dependency_overrides[get_task_store] = lambda: store
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_task_store, None)


@pytest.fixture()
def client() -> TestClient:
    """A TestClient for the FastAPI application."""
    return TestClient(app)


@pytest.fixture(scope="session")
def pg_url() -> Iterator[str]:
    """A libpq URI of a real Postgres: TEST_DATABASE_URL, else a testcontainers container.

    Fails (never skips) when neither is available.
    """
    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        yield url
        return
    try:
        from testcontainers.community.postgres import PostgresContainer
    except ImportError:  # older testcontainers
        from testcontainers.postgres import PostgresContainer  # type: ignore[no-redef]

    with PostgresContainer("postgres:16-alpine") as container:
        yield container.get_connection_url(driver=None)


@pytest.fixture()
def clean_db(pg_url: str) -> str:
    """The test database without a tasks table; returns its URL."""
    import psycopg

    with psycopg.connect(pg_url, autocommit=True) as conn:
        conn.execute("DROP TABLE IF EXISTS tasks")
    return pg_url


@pytest.fixture()
def contract_send() -> Iterator[Any]:
    """Send contract cases through the app with an in-memory store (validation is checked)."""
    from taskboard39_api.tasks import TaskStore, get_task_store

    app.dependency_overrides[get_task_store] = lambda: TaskStore()
    test_client = TestClient(app)

    def send(endpoint: str, body: dict[str, Any]) -> tuple[int, Any]:
        method, path = endpoint.split(" ", 1)
        response = test_client.request(method, path, json=body)
        try:
            return response.status_code, response.json()
        except ValueError:
            return response.status_code, response.text

    try:
        yield send
    finally:
        app.dependency_overrides.pop(get_task_store, None)
