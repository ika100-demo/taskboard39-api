---
spec_id: 002-store-tasks-in-postgres-so-they-survive
title: Store tasks in Postgres so they survive restarts and are shared by every instance
status: done
priority: P1
shape: service-python
parent: ika100-demo/taskboard39-gitops:001-persistent-tasks-in-postgres-with-web-ui
---

# 002 — Store tasks in Postgres so they survive restarts and are shared by every instance

## Problem

The taskboard39 Task API can create and list tasks, but keeps them in the memory of one process: every restart or redeploy (which happens on each merge to main in dev) loses all tasks, and two running instances would each show different lists. The website is still the bare template, so people can only reach tasks by calling the API directly. Until tasks survive a deploy and can be used from a browser, the taskboard is not usable by anyone who is not a developer.

## System context

Slice of the system plan `001-persistent-tasks-in-postgres-with-web-ui` in `ika100-demo/taskboard39-gitops` for `taskboard39-api` (service-python). The system criteria and the contract below are binding: every criterion of this spec implements one of them and names it: `(system AC-<NNN>.<n>)`.

### System criteria

- **AC-001.1** Given a task created through the API with `POST /tasks` `{"title": "Buy milk", "due_date": "2027-01-15"}`, when every instance of the Task API is restarted or replaced by a new deploy, then `GET /tasks` still returns that task exactly once with the same `id`, `title` and `due_date`.
- **AC-001.2** Given the Task API backed by the database, when clients create and list tasks, then the existing task contract still holds: `201` with a server-assigned string `id`, `title` and `due_date` (`null` when omitted) on create, `422` naming the field `title` or `due_date` for invalid input with no task created, two tasks with equal content get different `id`s, and `GET /tasks` returns `200` with every task in creation order, oldest first (`[]` when none exists). (guard)
- **AC-001.3** Given the database is unreachable, when a client sends `GET /tasks` or `POST /tasks`, then the response is `503` with a JSON error body, no task is created, and the API's readiness endpoint reports not ready; when the database is reachable again, both requests succeed again without restarting the API.

### Contract

Provider: `taskboard39-api`. Consumer: `taskboard39-web` (server-side, base URL from `TASK_API_URL`, e.g.
`http://taskboard39-api`). JSON in and out, no authentication (A3, API spec 001 A8). The endpoints are those of
taskboard39-api spec 001, unchanged; only `503` and the readiness behaviour are new.

### `POST /tasks`

Request body:

| Field | Type | Rule |
|---|---|---|
| `title` | string, required | JSON string only; trimmed; 1..200 characters after trimming; stored and returned trimmed |
| `due_date` | string or null, optional | `YYYY-MM-DD`, a real calendar date (`2027-02-30` rejected); past dates allowed; absent = `null` |

Other fields (such as `id`) are ignored.

Responses:

- `201` `{"id": "<non-empty string>", "title": "<trimmed>", "due_date": "YYYY-MM-DD" | null}`; the task is stored.
- `422` invalid input, FastAPI's standard body (see Errors); nothing is stored.
- `503` `{"detail": "Database unavailable"}` when the database cannot be reached; nothing is stored.

### `GET /tasks`

- `200` JSON array of `{"id", "title", "due_date"}`, every stored task exactly once, in creation order (oldest first),
  `[]` when none; no cap, no pagination (A7).
- `503` `{"detail": "Database unavailable"}` when the database cannot be reached.

### Probes

- `GET /health` → `200` while the process runs, independent of the database.
- `GET /ready` → `200 {"status": "ready"}` when a `SELECT 1` on the database succeeds within 2 s, else
  `503 {"status": "not ready"}`. Kubernetes then takes the pod out of the Service; it comes back by itself.

### Rules

```yaml
rules:
  - id: missing
    endpoint: POST /tasks
    field: title
    kind: required
    value: true
    provider: taskboard39-api
    consumers: [taskboard39-web]
  - id: string_too_short
    endpoint: POST /tasks
    field: title
    kind: min_length
    value: 1
    provider: taskboard39-api
    consumers: [taskboard39-web]
  - id: string_too_long
    endpoint: POST /tasks
    field: title
    kind: max_length
    value: 200
    provider: taskboard39-api
    consumers: [taskboard39-web]
```

The rule ids are the Pydantic error `type` values the API returns for each violation, so that the provider check can
match `detail[].type` against them.

Rules no tool checks:

- Lengths count characters after trimming leading and trailing whitespace: a title of only whitespace is too short
  (`string_too_short`) on both sides.
- `due_date`, when present and not null, is a string `YYYY-MM-DD` that is a real calendar date. The website's date
  input only produces such values or empty (sent as `null`), so it does no own date check; an API `422` naming
  `due_date` is shown at the due date field.
- The website sends `title` as typed (the API trims) and shows the trimmed title the API returns.

### Errors

```yaml
errors:
  status: 422
  body:
    list: detail
    field: loc
    rule: type
    message: msg
  unlisted:
    message: "Task could not be saved"
```

The `422` body is `{"detail": [{"type": "...", "loc": ["body", "<field>"], "msg": "...", "input": ...}]}`. `loc` is a
path; the field is its last element. The website treats an entry as naming a field when `loc` equals the field name or
is a path ending in it, and shows that entry's `msg` next to the field (title or due date), keeping the entered values.
An entry with `loc: ["body"]` (a body that is not an object) counts as unlisted.

Any other response to `POST /tasks` (`503`, any other status, a body that is not JSON, a timeout or a refused
connection) is unlisted: the website shows "Task could not be saved" at the form and keeps the entered values. Any
response to `GET /tasks` other than `200` with a JSON array, a timeout or a refused connection makes the start page
show "Tasks could not be loaded" instead of the list (AC-001.7).

### Timeouts

- Website → `GET /tasks`: 5 s total. On timeout or refused connection the page shows "Tasks could not be loaded";
  no retry within the request; the next page load tries again.
- Website → `POST /tasks`: 5 s total. On timeout or refused connection the form shows "Task could not be saved" and
  keeps its values; never retried automatically (a retry could create the task twice).
- API → Postgres: connect timeout 3 s, statement timeout 3 s, so that `GET /tasks` and `POST /tasks` answer `503`
  within 5 s when the database is down or slow. The connection pool discards broken connections and opens new ones on
  the next request, so the API recovers without a restart (AC-001.3). At startup an unreachable database does not stop
  the process: it starts, `/ready` answers `503`, and the schema is created on the first successful connection.
- API `/ready` → Postgres: 2 s.

### Contract rules

Copy: `contract/001-persistent-tasks-in-postgres-with-web-ui.json`, from plan `001-persistent-tasks-in-postgres-with-web-ui` at `ika100-demo/taskboard39-gitops@c4ae245`. The repo's contract check reads it.

| Rule | Endpoint | Field | Kind | Value | Status | Role |
|---|---|---|---|---|---|---|
| missing | POST /tasks | title | required | True | 422 | provider |
| string_too_long | POST /tasks | title | max_length | 200 | 422 | provider |
| string_too_short | POST /tasks | title | min_length | 1 | 422 | provider |

Errors: status 422; body `detail[]` of objects with `loc`, `type`, `msg`; responses the contract does not list: show "Task could not be saved".

### Provided by the system

The gitops part of this plan wires these for this repo; rely on them, do not ask for them again:

- resource `postgres`: env `DATABASE_URL`, `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`

### Notes for this repo

Read DATABASE_URL (injected by the platform's `uses: [postgres]`); create the schema at startup idempotently and
again lazily when the first start found no database. Replace the in-memory TaskStore behind get_task_store.
Order by a database-assigned sequence, not by timestamp. Keep the existing smoke tests; the write smoke stays dev-only.

## Stories

<!-- As a <persona>, I want <goal>, so that <benefit>. -->

## Acceptance criteria

- **AC-002.1** Given a task created with POST /tasks {"title": "Buy milk", "due_date": "2027-01-15"}, when the API process is stopped and a new one is started against the same database (DATABASE_URL), then GET /tasks returns that task exactly once with the same id, title and due_date (system AC-001.1)
- **AC-002.2** Given two API instances using the same database, when a task is created through one of them, then GET /tasks on the other returns it exactly once (system AC-001.1)
- **AC-002.3** Given an empty database, when a client sends GET /tasks, then the response is 200 with [] (system AC-001.2) (replaces AC-001.5)
- **AC-002.4** Given the database-backed API, when clients create and list tasks, then POST /tasks answers 201 with a server-assigned non-empty string id, the trimmed title and due_date (null when omitted), two tasks with equal content get different ids, and GET /tasks answers 200 with every task in creation order, oldest first, even for tasks created in the same millisecond (system AC-001.2)
- **AC-002.5** Given a POST /tasks whose title is missing, not a string, empty, only whitespace or longer than 200 characters, or whose due_date is not a YYYY-MM-DD calendar date, when it is sent, then the response is 422 with a detail entry whose loc is ["body", "title"] or ["body", "due_date"], and no row is written (system AC-001.2)
- **AC-002.6** Given the database is unreachable (also at startup), when a client sends GET /tasks or POST /tasks, then the response is 503 with {"detail": "Database unavailable"} within 5 seconds, no task is created, GET /ready answers 503 and GET /health stays 200 (system AC-001.3)
- **AC-002.7** Given the database was unreachable and is reachable again, when a client sends GET /tasks, POST /tasks and GET /ready without the API being restarted, then they answer 200, 201 and 200, and the tasks table exists (created by the API if missing) (system AC-001.3)

## Non-goals

## Assumptions

<!-- Spec 149: decisions taken by default, approved with the spec. One bullet each: - **A1** <the decision> (other option: <…>; affects AC-…). A revised one is struck through (~~…~~), never deleted. -->

## Open questions

<!-- Only what may not be decided by default (spec 149): security or access, money, destroying or migrating data, or a request too ambiguous to build. Approval is refused while any is open. Strike answered ones (~~…~~) and fold the answer into the criteria. -->

<!-- Priority levels (spec 196) for the product-manager's PRIORITY line: P0 an outage, data loss, a security problem, or something that blocks all other work; P1 a normal bug or feature; the fallback when nothing signals urgency; P2 cosmetic, a convenience, or something with an easy workaround. A reason is "P<n>: <phrase>", one of: P0: outage, data loss, security problem, blocks all other work; P1: normal bug or feature; P2: cosmetic, convenience, easy workaround. -->

## Changelog

- 2026-12-09 created from the system plan, with its criteria (spec 147)
- 2026-12-09 approved
- 2026-12-09 building
- 2026-12-09 done
