"""HTTP routes for tasks."""

from typing import Annotated

import structlog
from fastapi import APIRouter, Depends

from taskboard39_api.tasks.models import Task, TaskCreate
from taskboard39_api.tasks.store import TaskRepository, get_task_store

router = APIRouter(tags=["tasks"])
logger = structlog.get_logger(__name__)


@router.post("/tasks", status_code=201, response_model=Task)
def create_task(
    body: TaskCreate,
    store: Annotated[TaskRepository, Depends(get_task_store)],
) -> Task:
    """Create a task."""
    task = store.add(body)
    logger.info("task_created", task_id=str(task.id))
    return task


@router.get("/tasks", response_model=list[Task])
def list_tasks(
    store: Annotated[TaskRepository, Depends(get_task_store)],
) -> list[Task]:
    """List all tasks."""
    return store.list()
