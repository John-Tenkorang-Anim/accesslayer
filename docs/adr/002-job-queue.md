# ADR 002: A database-backed job queue for v0.1

**Status:** accepted (v0.1)

## Context
Processing must not happen inside the upload request. Jobs must survive crashes,
retry transient failures, and expose real progress. The README suggests Redis +
Celery/Dramatiq, and says to start with "something simple and proven".

## Decision
Jobs are rows in a `jobs` table. Workers claim them with an atomic conditional
`UPDATE` and hold a **lease** that is renewed at each stage. Explicit states
(QUEUED, PARSING, OCR, LAYOUT, SEMANTIC_PROCESSING, VALIDATING, READY, FAILED),
exponential backoff, a maximum number of attempts, and FAILED as the dead-letter state.

## Alternatives
- *Redis + Celery.* Two more moving parts (broker, result backend) for a single-user tool,
  and job state would still need to be mirrored to the database for the UI.
- *FastAPI BackgroundTasks.* Lost on restart; no retries; no visibility.

## Consequences
- `make dev` needs no extra services; state is inspectable with SQL.
- Polling adds a little latency (default 1 s) and won't scale to many workers on SQLite.
  On PostgreSQL, add `FOR UPDATE SKIP LOCKED` to the claim. When we need priorities,
  CPU/GPU pools and throughput (README stage 5), move to Redis/NATS behind the same
  `enqueue / claim / advance / complete / fail` interface.
