# Verification — 001 Create and list tasks in memory

**Result:** pass
**Commit:** 5a7e50e · **Base:** 120d587 · **Trace:** 7/7 criteria named by tests (smoke: AC-001.1, AC-001.6)

| Criterion | Verdict | Tests | Implementation | Notes |
|---|---|---|---|---|
| AC-001.1 | met | `tests/test_tasks.py::test_create_task_with_due_date`, `tests/test_smoke_tasks.py::test_smoke_create_task` | `src/taskboard39_api/tasks/router.py:15`, `src/taskboard39_api/tasks/store.py:14` | asserts 201, non-empty string `id`, `title`, `due_date` exactly as stated |
| AC-001.2 | met | `tests/test_tasks.py::test_create_task_without_due_date` | `src/taskboard39_api/tasks/models.py:17`, `src/taskboard39_api/tasks/models.py:22` | asserts 201 and `due_date is None` |
| AC-001.3 | met | `tests/test_tasks.py::test_invalid_title_is_rejected`, `::test_title_of_200_chars_is_accepted` | `src/taskboard39_api/tasks/models.py:13-16` | missing, 42, true, null, "", whitespace, 201 chars each: 422, `loc == ["body","title"]`, list unchanged (`[]` before and after); 200-char boundary accepted |
| AC-001.4 | met | `tests/test_tasks.py::test_invalid_due_date_is_rejected` | `src/taskboard39_api/tasks/models.py:19-26` | `"15.01.2027"`, `"2027-02-30"`, `42`, `""`: 422, `loc == ["body","due_date"]`, list stays `[]` |
| AC-001.5 | met | `tests/test_tasks.py::test_list_is_empty_on_fresh_service` | `src/taskboard39_api/tasks/router.py:26`, `src/taskboard39_api/tasks/store.py:20` | 200 and `[]` on a fresh store (dependency override, as design.md prescribes) |
| AC-001.6 | met | `tests/test_tasks.py::test_list_returns_created_tasks_oldest_first`, `tests/test_smoke_tasks.py::test_smoke_created_tasks_are_listed_in_order`, `::test_smoke_list_tasks_readonly` | `src/taskboard39_api/tasks/store.py:16-22` | list equals the decoded create responses in creation order (exactly once, equal fields, oldest first); lock-guarded append and copy |
| AC-001.7 | met | `tests/test_tasks.py::test_same_title_and_due_date_give_distinct_ids` | `src/taskboard39_api/tasks/store.py:15` | two listed tasks, distinct ids (`uuid4().hex`) |

## Non-goals

No persistence, no single-task read, update, complete or delete route, no filtering, sorting, search or pagination, no authentication, no time or time zone on the due date. No template-owned layout touched (`main.py` gains only the import and `include_router`, `src/taskboard39_api/main.py:16`, `:27`). ✔

## Deviations from the plan

- `due_date` is validated by a `mode="before"` `field_validator` (regex `\d{4}-\d{2}-\d{2}` plus `date.fromisoformat`, `src/taskboard39_api/tasks/models.py:19-26`) instead of design.md's `Annotated[date, Strict()]`. Acceptable: observable behaviour matches the contract (only a `YYYY-MM-DD` string that is a real date, or null/absent; 422 with `loc ["body","due_date"]` otherwise), proven by the AC-001.4 tests.
- `tests/conftest.py` (fixture `task_client`), `tests/test_tasks.py`, `tests/test_smoke_tasks.py` are in no task's `files`. Acceptable: acceptance tests and their fixture, written in the red-test phase before the tasks; the fixture follows design.md's isolation recipe.
- All tasks (t1, t2) are `done: true`. No `ux.md` (API only).

## Contract

Matches `design.md`: `POST /tasks` 201 `{id, title, due_date}`, 422 with FastAPI's default body (no custom handler), `GET /tasks` 200 array oldest first; unknown fields ignored (Pydantic default). No `contract/` copy, so no contract cases. ✔

## Mutation check (report only)

12 of 14 mutants of the changed code were caught by the acceptance tests (86 %; spec 152, report only).

Survived (a test that names the criterion would fail if it checked this):
- `src/taskboard39_api/tasks/models.py:15 1 → 2`
- `src/taskboard39_api/tasks/store.py:33 return value → None`
