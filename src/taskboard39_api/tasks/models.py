"""Task models."""

import re
from datetime import date
from typing import Annotated, Any

from pydantic import BaseModel, StrictStr, StringConstraints, field_validator

_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


class TaskCreate(BaseModel):
    title: Annotated[
        StrictStr,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
    ]
    due_date: date | None = None

    @field_validator("due_date", mode="before")
    @classmethod
    def _parse_due_date(cls, value: Any) -> date | None:
        if value is None:
            return None
        if not isinstance(value, str) or not _ISO_DATE.fullmatch(value):
            raise ValueError("due_date must be a string in YYYY-MM-DD format")
        return date.fromisoformat(value)


class Task(BaseModel):
    id: str
    title: str
    due_date: date | None
