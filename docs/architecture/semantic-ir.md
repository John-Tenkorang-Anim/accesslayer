# Semantic IR specification, version 0.1

The Semantic Intermediate Representation is the JSON document the pipeline
produces and every renderer consumes.

- Source of truth: `services/api/accesslayer/ir/schema.py` (Pydantic)
- TypeScript mirror: `apps/web/lib/ir.ts`
- Validator: `services/api/accesslayer/ir/validate.py`

Change all three, and this file, together.

## Principles

1. **Flat, ordered nodes.** `nodes` is a list in reading order. Sections are
   implied by `heading` nodes, as in HTML. This keeps renderers trivial and
   makes "reading order" a property you can diff and score.
2. **Provenance on everything.** Every node has `source`: one or more
   `{page, bbox}` references into the original PDF (points, origin at
   top-left). Paragraphs joined across a column or page break have several.
   A reader can always show the original.
3. **Exact and generated content never mix.** Anything a model wrote is a
   `GeneratedText` that names its `model`, `prompt_version` and
   `prediction_id`. Exact fields (`caption`, `rows`, `Equation.text`) hold
   only what the PDF contained.
4. **Uncertainty is explicit.** Every node has `confidence` (0 to 1) and
   `origin` (`text_layer`, `ocr`, `inferred`). Document-level findings live
   in `issues`.

## Document

| Field | Type | Meaning |
|---|---|---|
| `schema_version` | `"0.1"` | Version of this specification. |
| `document_id` | string | `doc_…` |
| `title` | string | From the largest text on page 1, else PDF metadata, else the file name. |
| `language` | string | BCP 47; `"en"` in v0.1 (detection is future work). |
| `page_count` | int | |
| `source_kind` | `native` \| `scanned` \| `mixed` | Whether pages had a text layer. |
| `page_sizes` | `[width, height][]` | Points, per page. |
| `nodes` | Node[] | In reading order. |
| `issues` | Issue[] | Findings shown in "About this conversion". |
| `pipeline_version` | string | Version of the code that produced this. |

## Common node fields

| Field | Type | Meaning |
|---|---|---|
| `id` | string | Unique in the document (`n1`, `n2`, …). Stable for the same input and pipeline version. |
| `type` | string | Discriminator; see below. |
| `source` | `{page, bbox}[]` | Where the node came from. |
| `confidence` | 0..1 | How sure the pipeline is. |
| `origin` | `text_layer` \| `ocr` \| `inferred` | How the content was obtained. |

## Node types

| `type` | Fields | Rendered as |
|---|---|---|
| `heading` | `level` (2–6; 1 is the title), `text`, `number` ("2.1") | `<h2>`–`<h6>` |
| `paragraph` | `text`, `role` (`body`, `abstract`, `authors`) | `<p>` |
| `list` | `items[]`, `ordered`, `role` (`body`, `references`) | `<ul>` / `<ol>` |
| `figure` | `number`, `caption`, `labels[]` (text inside the figure), `labels_from` (`text` exact, `ocr` recognised from a picture, `not_read`), `title?` (printed in a picture), `region_detected`, `description?` | `<figure>` + `<figcaption>` |
| `table` | `number`, `caption`, `header[]`, `rows[][]`, `structure_detected` | `<table>` with `th scope`, or a row-by-row list |
| `equation` | `number`, `row_numbers[]` (each row of a numbered system), `text` (exact), `spoken` (rule-based), `latex?`, `explanation?`, `symbols[]` | labeled group; MathML for `latex` |
| `code` | `text` (exact: indentation, blank lines), `language` (a guess: `r`, `python`, …, or null), `role` (`code`, `output`) | a code editor: people can edit and run a copy, then restore the original |
| `footnote` | `marker`, `text` | `<p class="footnote">` |
| `page_marker` | `page` | "Page N of the original" separator |
| `notice` | `severity`, `text` | a note, e.g. a scanned page that could not be read |

`?` marks fields that are `null` unless AI enrichment ran.

## GeneratedText

```json
{
  "text": "Loss falls steadily as training epochs increase.",
  "detail": "A single blue line descends from …",
  "uncertain": ["Exact y-axis values are not printed."],
  "model": "claude-opus-5-5",
  "prompt_version": "figure-v1",
  "prediction_id": "pred_…"
}
```

`prediction_id` links to the `predictions` table (inputs hash, latency,
tokens) and to any user feedback on the element.

## Issue

```json
{ "code": "table_structure_missing", "severity": "warning",
  "message": "The rows and columns of Table 2 could not be recovered. …",
  "node_id": "n41", "page": 6 }
```

Current codes: `no_headings`, `heading_level_skip`, `heading_levels_adjusted`,
`figure_without_text`, `table_structure_missing`, `table_uneven_rows`,
`equation_uncertain`, `notice`, `furniture_removed`, `ocr_used`,
`ai_partial`, `ai_limit`.

## Example

```json
{
  "schema_version": "0.1",
  "document_id": "doc_f7ffd7631e6841d28ade",
  "title": "Accessible Reading of Scientific Papers",
  "language": "en",
  "page_count": 2,
  "source_kind": "native",
  "nodes": [
    { "id": "n1", "type": "page_marker", "page": 1, "confidence": 1.0, "origin": "text_layer",
      "source": [{ "page": 1, "bbox": { "x0": 0, "y0": 0, "x1": 612, "y1": 792 } }] },
    { "id": "n6", "type": "heading", "level": 2, "number": "1", "text": "Introduction",
      "confidence": 0.95, "origin": "text_layer",
      "source": [{ "page": 1, "bbox": { "x0": 54, "y0": 241, "x1": 134, "y1": 250 } }] },
    { "id": "n14", "type": "table", "number": "1",
      "caption": "Table 1: Accuracy and latency by model.",
      "structure_detected": true,
      "header": ["Model", "Accuracy", "Latency"],
      "rows": [["A", "91%", "12 ms"], ["B", "94%", "30 ms"]],
      "confidence": 0.7, "origin": "text_layer",
      "source": [{ "page": 1, "bbox": { "x0": 318, "y0": 242, "x1": 558, "y1": 291 } }] }
  ],
  "issues": [],
  "pipeline_version": "0.1.0"
}
```

## Versioning

Additive changes (a new optional field, a new node type renderers can skip)
bump the minor version. Renaming or removing a field, or changing its
meaning, bumps the major version, and the reader must handle both while old
documents exist.
