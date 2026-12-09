---
spec_id: 001-create-and-list-tasks-in-memory
shape: service-python
spec_hash: ff570acd8251
summary: In-memory task store with POST /tasks (create) and GET /tasks (list)
tasks:
  - id: t1
    title: Add task models and thread-safe in-memory TaskStore
    files: [src/taskboard39_api/tasks/__init__.py, src/taskboard39_api/tasks/models.py, src/taskboard39_api/tasks/store.py, tests/test_task_store.py]
    covers: [AC-001.3, AC-001.4, AC-001.6, AC-001.7]
    parallel_safe: true
    depends_on: []
    done: true
  - id: t2
    title: Expose POST /tasks and GET /tasks and wire the router into the app
    files: [src/taskboard39_api/tasks/router.py, src/taskboard39_api/tasks/__init__.py, src/taskboard39_api/main.py]
    covers: [AC-001.1, AC-001.2, AC-001.3, AC-001.4, AC-001.5, AC-001.6, AC-001.7]
    parallel_safe: true
    depends_on: [t1]
    done: true
---

# Plan — 001 Create and list tasks in memory

Contract and module layout: [design.md](design.md). No new packages, no gitops change (no new env, port or probe).

## t1 — Add task models and thread-safe in-memory TaskStore

**Files:** src/taskboard39_api/tasks/__init__.py, src/taskboard39_api/tasks/models.py, src/taskboard39_api/tasks/store.py, tests/test_task_store.py
**Covers:** AC-001.3, AC-001.4, AC-001.6, AC-001.7
**Goal:** the validated request model, the task model and the store that keeps tasks in creation order with unique ids, with no HTTP yet.

**Implementation notes:**
- `models.py`: `TaskCreate` and `Task` exactly as in design.md "Python interface". `title` uses `StrictStr` + `StringConstraints(strip_whitespace=True, min_length=1, max_length=200)`; `due_date` uses `Annotated[date, Strict()] | None = None` so `42` and date-time strings are rejected.
- `store.py`: `TaskStore` with a `list[Task]` and a `threading.Lock`; `add()` builds `Task(id=uuid.uuid4().hex, title=data.title, due_date=data.due_date)` and appends under the lock; `list()` returns a copy; `clear()` empties it. Module-level `_store = TaskStore()` and `get_task_store() -> TaskStore`.
- `__init__.py`: export `TaskStore`, `get_task_store`, `TaskCreate`, `Task` (t2 adds `router`).
- `tests/test_task_store.py` (unit): order preserved, distinct ids for equal input, `list()` returns a copy, `clear()`; `TaskCreate` trims the title and rejects empty/whitespace/201-char/non-string titles and `"15.01.2027"`, `"2027-02-30"`, `42` as `due_date`.
- mypy strict: annotate everything.

**Done when:** `devbox run test` passes `tests/test_task_store.py` and `devbox run quality` is green. No acceptance test passes yet (no endpoint).

## t2 — Expose POST /tasks and GET /tasks and wire the router into the app

**Files:** src/taskboard39_api/tasks/router.py, src/taskboard39_api/tasks/__init__.py, src/taskboard39_api/main.py
**Covers:** AC-001.1, AC-001.2, AC-001.3, AC-001.4, AC-001.5, AC-001.6, AC-001.7
**Goal:** the HTTP contract of design.md, served by the app.

**Implementation notes:**
- `router.py`: `router = APIRouter(tags=["tasks"])`.
  - `@router.post("/tasks", status_code=201, response_model=Task)` `def create_task(body: TaskCreate, store: Annotated[TaskStore, Depends(get_task_store)]) -> Task: return store.add(body)`.
  - `@router.get("/tasks", response_model=list[Task])` `def list_tasks(store: ...) -> list[Task]: return store.list()`.
  - Sync handlers (thread pool), matching the existing endpoints; the store's lock makes them safe.
- `__init__.py`: also export `router`.
- `main.py`: `from .tasks import router as tasks_router`; `app.include_router(tasks_router)` after the middleware setup. Nothing else changes.
- Validation errors stay on FastAPI's default handler (`422`, `detail[].loc == ["body", "<field>"]`); do not add a custom exception handler.
- Optional structured log line on create (`task_created`, `task_id`) via structlog; never log the title at INFO.

**Done when:** the acceptance tests for AC-001.1 to AC-001.7 pass (they isolate state by overriding `get_task_store` with a fresh `TaskStore`), the existing health/metrics tests still pass, and `devbox run ci` is green.
