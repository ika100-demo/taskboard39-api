"""Task models."""

from datetime import date
from typing import Annotated

from pydantic import BaseModel, Strict, StrictStr, StringConstraints


class TaskCreate(BaseModel):
    title: Annotated[
        StrictStr,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
    ]
    due_date: Annotated[date, Strict()] | None = None


class Task(BaseModel):
    id: str
    title: str
    due_date: date | None
