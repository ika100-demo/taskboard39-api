"""Thread-safe in-memory task store."""

import threading
import uuid

from taskboard39_api.tasks.models import Task, TaskCreate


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

    def clear(self) -> None:
        with self._lock:
            self._tasks.clear()


_store = TaskStore()


def get_task_store() -> TaskStore:
    return _store
