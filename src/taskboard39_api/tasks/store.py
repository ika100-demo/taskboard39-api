"""Thread-safe in-memory task store."""

import builtins
import threading
import uuid
from typing import Protocol

from fastapi import Request

from taskboard39_api.tasks.models import Task, TaskCreate


class StoreUnavailableError(Exception):
    """The task storage cannot be reached."""


class TaskRepository(Protocol):
    def add(self, data: TaskCreate) -> Task: ...

    def list(self) -> builtins.list[Task]: ...

    def ping(self) -> bool: ...


class TaskStore:
    def __init__(self) -> None:
        self._tasks: list[Task] = []
        self._lock = threading.Lock()

    def add(self, data: TaskCreate) -> Task:
        task = Task(id=uuid.uuid4().hex, title=data.title, due_date=data.due_date)
        with self._lock:
            self._tasks.append(task)
        return task

    def list(self) -> list[Task]:
        with self._lock:
            return self._tasks.copy()

    def ping(self) -> bool:
        return True

    def clear(self) -> None:
        with self._lock:
            self._tasks.clear()


class UnconfiguredTaskStore:
    """Store used when DATABASE_URL is not set: every operation is unavailable."""

    def add(self, data: TaskCreate) -> Task:
        raise StoreUnavailableError("DATABASE_URL is not configured")

    def list(self) -> builtins.list[Task]:
        raise StoreUnavailableError("DATABASE_URL is not configured")

    def ping(self) -> bool:
        return False


def get_task_store(request: Request) -> TaskRepository:
    store: TaskRepository = request.app.state.task_store
    return store
