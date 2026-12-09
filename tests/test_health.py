"""Smoke tests for health/ready/ping endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient

from taskboard39_api.main import app, create_app
from taskboard39_api.tasks import TaskStore, get_task_store


def test_health_returns_ok(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_returns_ready(client: TestClient) -> None:
    app.dependency_overrides[get_task_store] = lambda: TaskStore()
    try:
        response = client.get("/ready")
    finally:
        app.dependency_overrides.pop(get_task_store, None)
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_unconfigured_app_is_not_ready_but_healthy() -> None:
    with TestClient(create_app({})) as unconfigured:
        ready = unconfigured.get("/ready")
        health = unconfigured.get("/health")
    assert ready.status_code == 503
    assert ready.json() == {"status": "not ready"}
    assert health.status_code == 200


def test_ping_returns_project_name(client: TestClient) -> None:
    response = client.get("/ping")
    assert response.status_code == 200
    assert response.json() == {"pong": "taskboard39-api"}
