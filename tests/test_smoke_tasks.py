"""Smoke tests for spec 001 (AC-001.1, AC-001.6): reach the service through its base URL only."""

from __future__ import annotations

import uuid

import httpx
import pytest


@pytest.mark.smoke
@pytest.mark.writes
def test_smoke_create_task(smoke_base_url: str) -> None:  # AC-001.1
    title = f"smoke-{uuid.uuid4()}"
    response = httpx.post(
        smoke_base_url + "/tasks", json={"title": title, "due_date": "2027-01-15"}, timeout=10
    )
    assert response.status_code == 201
    body = response.json()
    assert isinstance(body["id"], str)
    assert body["id"] != ""
    assert body["title"] == title
    assert body["due_date"] == "2027-01-15"


@pytest.mark.smoke
def test_smoke_list_tasks_readonly(smoke_base_url: str) -> None:  # AC-001.6
    response = httpx.get(smoke_base_url + "/tasks", timeout=10)
    assert response.status_code == 200
    tasks = response.json()
    assert isinstance(tasks, list)
    for task in tasks:
        assert set(task) == {"id", "title", "due_date"}
    assert len({task["id"] for task in tasks}) == len(tasks)


@pytest.mark.smoke
@pytest.mark.writes
def test_smoke_created_tasks_are_listed_in_order(smoke_base_url: str) -> None:  # AC-001.6
    created = []
    for _ in range(2):
        response = httpx.post(
            smoke_base_url + "/tasks", json={"title": f"smoke-{uuid.uuid4()}"}, timeout=10
        )
        assert response.status_code == 201
        created.append(response.json())
    listed = httpx.get(smoke_base_url + "/tasks", timeout=10).json()
    ids = [task["id"] for task in listed]
    for task in created:
        assert ids.count(task["id"]) == 1
        assert task in listed
    assert ids.index(created[0]["id"]) < ids.index(created[1]["id"])
