"""Unit tests for task models and the in-memory store."""

from datetime import date
from typing import Any

import pytest
from fastapi import Request
from pydantic import ValidationError

from taskboard39_api.main import create_app
from taskboard39_api.tasks import TaskCreate, TaskStore, get_task_store


def test_order_preserved() -> None:
    store = TaskStore()
    for title in ["a", "b", "c"]:
        store.add(TaskCreate(title=title))
    assert [t.title for t in store.list()] == ["a", "b", "c"]


def test_distinct_ids_for_equal_input() -> None:
    store = TaskStore()
    data = TaskCreate.model_validate_json('{"title": "x", "due_date": "2027-01-15"}')
    first, second = store.add(data), store.add(data)
    assert first.id != second.id
    assert len(store.list()) == 2


def test_list_returns_copy() -> None:
    store = TaskStore()
    store.add(TaskCreate(title="a"))
    store.list().clear()
    assert len(store.list()) == 1


def test_clear() -> None:
    store = TaskStore()
    store.add(TaskCreate(title="a"))
    store.clear()
    assert store.list() == []


def test_get_task_store_returns_app_state_store() -> None:
    app = create_app({})
    request = Request({"type": "http", "app": app})
    assert get_task_store(request) is app.state.task_store


def test_in_memory_store_ping() -> None:
    assert TaskStore().ping() is True


def test_title_trimmed() -> None:
    assert TaskCreate.model_validate({"title": "  hi  "}).title == "hi"


def test_title_200_chars_accepted() -> None:
    assert len(TaskCreate.model_validate({"title": "a" * 200}).title) == 200


@pytest.mark.parametrize("title", ["", "   ", "a" * 201, 42, None, ["a"]])
def test_bad_title_rejected(title: Any) -> None:
    with pytest.raises(ValidationError):
        TaskCreate.model_validate({"title": title})


def test_missing_title_rejected() -> None:
    with pytest.raises(ValidationError):
        TaskCreate.model_validate({})


def test_due_date_valid_json() -> None:
    data = TaskCreate.model_validate_json('{"title": "x", "due_date": "2027-01-15"}')
    assert data.due_date == date(2027, 1, 15)


def test_due_date_optional() -> None:
    assert TaskCreate.model_validate({"title": "x"}).due_date is None


@pytest.mark.parametrize("raw", ['"15.01.2027"', '"2027-02-30"', "42"])
def test_bad_due_date_rejected_json(raw: str) -> None:
    with pytest.raises(ValidationError):
        TaskCreate.model_validate_json(f'{{"title": "x", "due_date": {raw}}}')


@pytest.mark.parametrize("value", ["15.01.2027", "2027-02-30", 42])
def test_bad_due_date_rejected_python(value: Any) -> None:
    with pytest.raises(ValidationError):
        TaskCreate.model_validate({"title": "x", "due_date": value})


def test_unknown_fields_ignored() -> None:
    assert TaskCreate.model_validate({"title": "x", "extra": 1}).title == "x"
