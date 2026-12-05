# ADR 001: A flat, provenance-carrying Semantic IR stored as JSON

**Status:** accepted (v0.1)

## Context
Every feature (reader views, AI enrichment, evaluation, a future API) needs one
shared representation of a document's meaning. The README treats this IR as
the project's central contribution. The schema will change often while we learn.

## Decision
- The IR is a JSON document defined by Pydantic models (`accesslayer/ir/schema.py`), mirrored in TypeScript.
- Nodes are a **flat list in reading order**; sections are implied by headings.
- Every node carries **provenance** (`page` + `bbox`), **confidence** and **origin**.
- AI output is isolated in `GeneratedText` fields that name the model and prompt version.
- The IR is stored as a file in object storage (`semantic.json`), not as database rows.

## Alternatives
- *A nested tree (Document > Section > Paragraph).* Closer to the README sketch, but every
  renderer and metric would have to walk it, and wrong nesting is a new failure mode.
  A tree can be derived from headings whenever needed (the reader's table of contents does).
- *Rows per node in PostgreSQL / JSONB.* Useful for querying across documents later;
  premature while the schema changes weekly.
- *An existing format (DocTags, JATS, PDF/UA tags).* Good targets to *export* to later,
  but none separates generated from exact content the way we need.

## Consequences
- Renderers are simple loops; reading order is a sequence you can score.
- Changing the schema means changing three files (Python, TypeScript, docs).
- Cross-document queries need the file to be loaded; revisit with JSONB when needed.
