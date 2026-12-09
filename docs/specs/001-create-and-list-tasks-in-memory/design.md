# Design — 001 Create and list tasks in memory

## Decisions

- Tasks live in one process-local `TaskStore` (a list guarded by a `threading.Lock`, because FastAPI runs sync handlers in a thread pool). It is handed to the routes through the FastAPI dependency `get_task_store`, so that tests swap in a fresh store with `app.dependency_overrides` and storage can later be replaced behind the same interface. Feature-local and explicitly temporary (non-goal: persistence), so no ADR.
- The routes live in an `APIRouter` in a new `tasks` package that `main.py` includes; `main.py` keeps only app wiring.
- `id` is `uuid.uuid4().hex` (32 lowercase hex chars): opaque, non-empty, unique per process without a counter (A6, AC-001.7).
- Validation is done by Pydantic v2 on the request model; invalid input returns FastAPI's standard `422` body (A5). `title` is a strict string stripped of leading/trailing whitespace, then 1..200 chars (A4, AC-001.3). `due_date` is a **strict** `datetime.date`: lax mode would accept `42` as a Unix timestamp and date-time strings, which AC-001.4 forbids; strict mode accepts only a JSON string `YYYY-MM-DD` that is a real calendar date, or `null`/absent (A2, AC-001.4). Past dates are accepted (A3).
- Unknown request fields, including a client-sent `id`, are ignored (Pydantic default `extra="ignore"`) (A6).

## Modules

| Module | Responsibility | New / changed |
|---|---|---|
| `src/taskboard39_api/tasks/__init__.py` | re-exports `router`, `TaskStore`, `get_task_store` | new |
| `src/taskboard39_api/tasks/models.py` | `TaskCreate` (request), `Task` (stored + response) | new |
| `src/taskboard39_api/tasks/store.py` | `TaskStore` (thread-safe in-memory list), module-level instance, `get_task_store()` | new |
| `src/taskboard39_api/tasks/router.py` | `POST /tasks`, `GET /tasks` | new |
| `src/taskboard39_api/main.py` | `app.include_router(tasks.router)` | changed |

## Contract

No authentication (A8). JSON in and out.

### `POST /tasks`

Request body (JSON object):

| Field | Type | Rule |
|---|---|---|
| `title` | string, required | JSON string only (no number/bool coercion); trimmed; 1..200 characters after trimming |
| `due_date` | string or null, optional | `YYYY-MM-DD`, a real calendar date (`2027-02-30` rejected); past dates allowed; absent = `null` |

Other fields (e.g. `id`) are ignored.

Responses:

- `201 Created`, body `{"id": str, "title": str, "due_date": str | null}`; `id` is a non-empty server-assigned string, `title` is the trimmed title, `due_date` is `"YYYY-MM-DD"` or `null` (AC-001.1, AC-001.2).
- `422 Unprocessable Entity` on invalid input, FastAPI's standard body; no task is stored (AC-001.3, AC-001.4):

  ```json
  {"detail": [{"type": "string_too_long", "loc": ["body", "title"], "msg": "...", "input": "...", "ctx": {...}}]}
  ```

  Each offending field appears as an entry whose `loc` is `["body", "<field>"]`, i.e. `["body", "title"]` or `["body", "due_date"]`. Tests assert on `loc`, not on `type` or `msg` text. A body that is not a JSON object yields an entry with `loc: ["body"]`.

### `GET /tasks`

- `200 OK`, body: JSON array of `{"id": str, "title": str, "due_date": str | null}`, every task created since process start exactly once, oldest first; `[]` when none (AC-001.5, AC-001.6, AC-001.7). No pagination, no cap (A7).

### Python interface (for tests)

```python
# taskboard39_api.tasks.models
class TaskCreate(BaseModel):
    title: Annotated[StrictStr, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    due_date: Annotated[date, Strict()] | None = None

class Task(BaseModel):
    id: str
    title: str
    due_date: date | None

# taskboard39_api.tasks.store
class TaskStore:
    def add(self, data: TaskCreate) -> Task: ...   # assigns uuid4().hex, appends under lock
    def list(self) -> list[Task]: ...              # copy, creation order
    def clear(self) -> None: ...

def get_task_store() -> TaskStore: ...            # returns the module-level instance
```

Test isolation: acceptance tests override the dependency with a fresh store per test,
`app.dependency_overrides[get_task_store] = lambda: store` where `store = TaskStore()`, and remove the override afterwards.

## Data

In memory only: `list[Task]` in the process. Lost on restart; not shared between replicas (non-goal).
