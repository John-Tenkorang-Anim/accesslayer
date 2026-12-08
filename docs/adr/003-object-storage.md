# ADR 003: Local file storage behind a Storage protocol

**Status:** accepted (v0.1)

## Context
Original PDFs and generated IR need durable storage. Production should use
S3-compatible storage with private buckets and signed URLs ([project plan](../project-plan.md), section 23).

## Decision
A small `Storage` protocol (`put`, `get`, `exists`, `path`, `delete_prefix`) with a
`LocalStorage` implementation under `.data/objects/`. Writes are atomic
(temp file + rename). Keys are validated so they cannot escape the root.

## Alternatives
- *MinIO from day one.* Realistic, but needs Docker for every contributor before
  they can see anything work.

## Consequences
- Adding `S3Storage` touches one file. Nothing else knows where bytes live.
- Page images are rendered on request from the original PDF rather than stored.
  This is simpler and always consistent; add caching if it becomes a hot path.
