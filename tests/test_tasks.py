"""Acceptance tests for spec 001: create and list tasks in memory."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient


def _locs(response: Any) -> list[list[Any]]:
    return [entry["loc"] for entry in response.json()["detail"]]


def test_create_task_with_due_date(task_client: TestClient) -> None:  # AC-001.1
    response = task_client.post("/tasks", json={"title": "Buy milk", "due_date": "2027-01-15"})
    assert response.status_code == 201
    body = response.json()
    assert isinstance(body["id"], str)
    assert body["id"] != ""
    assert body["title"] == "Buy milk"
    assert body["due_date"] == "2027-01-15"


def test_create_task_without_due_date(task_client: TestClient) -> None:  # AC-001.2
    response = task_client.post("/tasks", json={"title": "Call Bob"})
    assert response.status_code == 201
    body = response.json()
    assert body["title"] == "Call Bob"
    assert body["due_date"] is None


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"title": 42},
        {"title": True},
        {"title": None},
        {"title": ""},
        {"title": "   "},
        {"title": "x" * 201},
    ],
)
def test_invalid_title_is_rejected(  # AC-001.3
    task_client: TestClient, payload: dict[str, Any]
) -> None:
    before = task_client.get("/tasks")
    response = task_client.post("/tasks", json=payload)
    assert response.status_code == 422
    assert ["body", "title"] in _locs(response)
    after = task_client.get("/tasks")
    assert after.status_code == 200
    assert after.json() == before.json() == []


def test_title_of_200_chars_is_accepted(task_client: TestClient) -> None:  # AC-001.3
    response = task_client.post("/tasks", json={"title": "x" * 200})
    assert response.status_code == 201


@pytest.mark.parametrize("due_date", ["15.01.2027", "2027-02-30", 42, ""])
def test_invalid_due_date_is_rejected(task_client: TestClient, due_date: Any) -> None:  # AC-001.4
    response = task_client.post("/tasks", json={"title": "Pay rent", "due_date": due_date})
    assert response.status_code == 422
    assert ["body", "due_date"] in _locs(response)
    assert task_client.get("/tasks").json() == []


def test_list_is_empty_on_fresh_service(task_client: TestClient) -> None:  # AC-001.5
    response = task_client.get("/tasks")
    assert response.status_code == 200
    assert response.json() == []


def test_list_returns_created_tasks_oldest_first(task_client: TestClient) -> None:  # AC-001.6
    payloads = [
        {"title": "First", "due_date": "2027-01-01"},
        {"title": "Second"},
        {"title": "Third", "due_date": "2026-12-31"},
    ]
    created = []
    for payload in payloads:
        response = task_client.post("/tasks", json=payload)
        assert response.status_code == 201
        created.append(response.json())
    listed = task_client.get("/tasks")
    assert listed.status_code == 200
    assert listed.json() == created


def test_same_title_and_due_date_give_distinct_ids(task_client: TestClient) -> None:  # AC-001.7
    payload = {"title": "Water plants", "due_date": "2027-03-01"}
    first = task_client.post("/tasks", json=payload).json()
    second = task_client.post("/tasks", json=payload).json()
    listed = task_client.get("/tasks").json()
    assert len(listed) == 2
    assert first["id"] != second["id"]
    assert [t["id"] for t in listed] == [first["id"], second["id"]]
