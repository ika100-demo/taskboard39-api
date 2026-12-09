---
spec_id: 001-create-and-list-tasks-in-memory
title: Create and list tasks in memory
status: done
priority: P1
shape: service-python
---

# 001 — Create and list tasks in memory

## Problem

The Task API has health, readiness and metrics endpoints but nothing a user can use yet: there are no tasks. Clients of the taskboard39 system (such as a web front end) need a way to record a task with a title and an optional due date and to see the tasks recorded so far. Keeping the tasks in memory gives the system its first real feature without deciding on storage yet; tasks are lost when the service restarts, which is acceptable at this stage.

## Stories

As a taskboard user, I want to create a task with a title and, if I like, a due date, so that I can record what I have to do.

As a taskboard user, I want to list all tasks, so that I can see what I have recorded.

## Acceptance criteria

- **AC-001.1** Given a running service, when a client sends `POST /tasks` with `{"title": "Buy milk", "due_date": "2027-01-15"}`, then the response is `201` with a JSON object holding a server-assigned non-empty string `id`, `"title": "Buy milk"` and `"due_date": "2027-01-15"`. (smoke)
- **AC-001.2** Given a running service, when a client sends `POST /tasks` with `{"title": "Call Bob"}` and no `due_date`, then the response is `201` and the returned task has `"due_date": null`.
- **AC-001.3** Given a request to `POST /tasks` whose `title` is missing, not a string, empty or only whitespace, or longer than 200 characters, when it is sent, then the response is `422` with an error body naming the field `title`, and no task is created (the list from `GET /tasks` is unchanged).
- **AC-001.4** Given a request to `POST /tasks` whose `due_date` is present but not a calendar date in the form `YYYY-MM-DD` (for example `"15.01.2027"`, `"2027-02-30"` or `42`), when it is sent, then the response is `422` with an error body naming the field `due_date`, and no task is created.
- ~~**AC-001.5**~~ superseded by AC-002.3 on 2026-12-09: Given a service in which no task has been created since it started, when a client sends `GET /tasks`, then the response is `200` with an empty JSON array `[]`.
- **AC-001.6** Given tasks created one after another, when a client sends `GET /tasks`, then the response is `200` with a JSON array containing every created task exactly once, each with `id`, `title` and `due_date` equal to what its create response returned, in the order of creation (oldest first). (smoke)
- **AC-001.7** Given two tasks created with the same title and due date, when they are listed, then they appear as two tasks with different `id` values.

## Non-goals

- Persistence across restarts or sharing tasks between replicas: tasks live in the memory of one process and are lost when it restarts.
- Reading a single task, updating, completing or deleting tasks.
- Filtering, sorting options, search and pagination of the list.
- Users, authentication and per-user task lists (may come in a later spec).
- Times of day or time zones on the due date.

## Assumptions

- **A1** The endpoints are `POST /tasks` (create) and `GET /tasks` (list), JSON in and out (other option: a versioned prefix such as `/api/v1/tasks`; affects AC-001.1 to AC-001.7).
- **A2** The due date is a calendar date `YYYY-MM-DD` without time or time zone (other option: an ISO 8601 date-time; affects AC-001.1, AC-001.4).
- **A3** Due dates in the past are accepted (other option: reject them with `422`; affects AC-001.4).
- **A4** The title is 1 to 200 characters after trimming leading and trailing whitespace, and it is stored and returned trimmed (other option: store it exactly as sent, or a different limit; affects AC-001.1, AC-001.3).
- **A5** Invalid input answers `422` with the framework's standard validation error body, which names the offending field (other option: `400` with a custom error format; affects AC-001.3, AC-001.4).
- **A6** The `id` is a server-assigned opaque string unique within the running process; ids sent by the client and unknown fields are ignored (other option: sequential integer ids; affects AC-001.1, AC-001.7).
- **A7** The list returns all tasks in creation order without a cap on the number of tasks (other option: newest first, or a maximum number of stored tasks; affects AC-001.6).
- **A8** Every caller may create and list tasks without authentication, like the existing endpoints; authentication may come in a later spec (other option: require a token; affects AC-001.1 to AC-001.7) (answered by the user 2026-12-09).
## Open questions

- ~~May every caller create and list tasks without authentication, like the existing endpoints? (suggested: yes, no authentication in this spec; users and access control come in a later spec; affects AC-001.1 to AC-001.7)~~ Answered 2026-12-09: yes, open like the existing endpoints; recorded in A8 and the non-goal "Users, authentication and per-user task lists".

## Changelog

- 2026-12-09 created
- 2026-12-09 priority P1 proposed: P1: normal bug or feature
- 2026-12-09 amended: access question answered (no authentication), recorded as A8; no criteria changed
- 2026-12-09 approved
- 2026-12-09 building
- 2026-12-09 done
- 2026-12-09 AC-001.5 superseded by AC-002.3
