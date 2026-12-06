# Architecture

This is a map of how AccessLayer v0.1 works, for anyone reading the code for
the first time. The README explains *why*; this explains *where*.

## The one idea

AccessLayer is built like a compiler:

```
PDF  ──parse once──▶  Semantic IR (JSON)  ──render many ways──▶  accessible reader
```

The **Semantic IR** is the contract in the middle. The pipeline only produces
it; the reader only consumes it. Changing how tables are *detected* never
touches how tables are *shown*, and a new view (large print, audio, an API
for other products) needs no new parsing.

## Components

```
 Browser ── Next.js reader (apps/web) ──HTTP──▶ FastAPI (services/api/accesslayer/api)
            /api/... is forwarded to the API; the sign-in cookie goes with it
                                                  │  upload → store PDF → enqueue job → 202
                                                  ▼
                                         jobs table (durable queue)
                                                  │  claimed with a lease
                                                  ▼
                                         Worker (accesslayer/jobs/worker.py)
                                                  │
                     ┌────────────────────────────┴───────────────────────────┐
                     ▼                                                        ▼
          Pipeline (accesslayer/pipeline)                          Model gateway (accesslayer/ai)
          deterministic: PDF → IR                                  only when the uploader opts in
                     │                                                        │
                     └──────────────▶ validated IR ◀── descriptions added ────┘
                                          │
                                          ▼
                     object storage: documents/<id>/semantic.json
```

| Piece | Where | Responsibility |
|---|---|---|
| Semantic IR | `services/api/accesslayer/ir/` | Node types, provenance, validation. Spec: [semantic-ir.md](semantic-ir.md). |
| Pipeline | `services/api/accesslayer/pipeline/` | PDF → IR. No database, no HTTP, no AI. |
| Model gateway | `services/api/accesslayer/ai/` | The only code that calls a model. Caches, logs, isolates failures. |
| Job queue | `services/api/accesslayer/jobs/` | Durable jobs, leases, retries, explicit states. |
| API | `services/api/accesslayer/api/` | Upload, the labelled example document (`POST /documents/example`), status, IR, page images, feedback, delete. Every document route needs a signed-in account and answers 404 for anyone else's document. |
| Accounts | `services/api/accesslayer/auth.py`, `api/accounts.py` | Sign-up, sign-in and sign-out (`/auth/...`): scrypt password hashes, a session cookie whose hash is stored in `auth_sessions`. `accesslayer-user` manages accounts from the command line. |
| Storage | `services/api/accesslayer/storage.py` | Local files now; the `Storage` protocol allows S3/MinIO later. |
| Web app | `apps/web/` | Landing (`/`), workspace (`/workspace`), reader (`/documents/{id}/pages/{n}`), Visual Explorer (`/explorer`, `/documents/{id}/figures/{nodeId}`), reading preferences (`/preferences`), sign-in (`/signin`). `proxy.ts` sends signed-out visitors to sign in; server components call the API with the visitor's cookie (`lib/serverApi.ts`). Code is grouped by feature under `apps/web/features/`; styles live in `apps/web/styles/`, one file per area, all colours from `tokens.css`. |
| Evaluation | `services/api/accesslayer/evaluation/` | Scores the pipeline against annotated PDFs. |

## The pipeline, stage by stage

Each stage is one file in `pipeline/`, and `run.py` calls them in order. The
job's state in the database follows the stages, so the progress the user sees
is real.

| Job state | What happens | Files |
|---|---|---|
| `PARSING` | Open and validate the PDF (not a PDF? encrypted? too long?). Extract text with font, size, weight and position. Split blocks where size or weight changes, so a heading glued to its paragraph becomes two blocks. Merge pieces of one printed line that the PDF stored separately, and keep subscripts, superscripts and italic math variables as `marks` on the paragraph. | `extract.py` |
| `OCR` | Only for pages with no text layer. Uses Tesseract through PyMuPDF if installed; otherwise the reader is told plainly that the page could not be read. Skipped when not needed. | `extract.py` |
| `LAYOUT` | Remove running headers, footers, page numbers and manuscript line numbers. Find tables (`tables.py`), then display equations (`display_math.py`), then figures (`figures.py`). Text inside a figure becomes its `labels`, not body text. | `artifacts.py`, `tables.py`, `display_math.py`, `figures.py` |
| `SEMANTIC_PROCESSING` | Order each page with recursive XY-cut (`reading_order.py`). Classify blocks (`classify.py`). Assemble nodes and repair what layout broke: join paragraphs split across columns and pages, merge list fragments, build the reference list, assign heading levels (`build.py`). Then optional AI enrichment. | `reading_order.py`, `classify.py`, `build.py`, `ai/enrich.py` |
| `VALIDATING` | Integrity checks (fail the job if broken) and accessibility findings (shown to the user). | `ir/validate.py` |
| `READY` / `FAILED` | IR written to storage, or a plain-language error is recorded. | `jobs/worker.py` |

### Equations are rebuilt, not photographed

`display_math.py` reads each glyph of a display equation with its font, size
and position, and rebuilds the two-dimensional structure: a smaller glyph above
or below the baseline is a superscript or subscript, a short rule with rows
above and below is a fraction, rows above and below a big operator (∑, ∏, max)
are its limits, and the number at the right margin, such as "(3)", is the
equation number. Glyphs in TeX's extension font (big brackets, sums) have no
Unicode in the PDF, so they are named from the font file itself. The result is
written as MathML (which browsers typeset natively and screen readers read),
LaTeX (for copying), plain text and a spoken form. No equation is shown as an
image.

The rules are about typesetting, not about any one paper:

- **Which lines are equations.** A display is set off: centred or indented,
  not starting at the column's margin with a word of prose. A line with three
  or more prose words is running text, even if it holds symbols, so maths in a
  sentence stays in the sentence. Footnotes, tick labels and algorithm steps
  ("3: for each …") are not equations.
- **Rows.** Lines are matched by their baseline band, not their bounding box,
  because a tall ∑ or fraction reaches into the next line. Lines never join
  across the gutter between two columns.
- **Structure.** Square roots (√ with its overline), wide accents (x̂, Ã),
  cases (a tall brace with rows beside it), limits, fractions, and words set
  in maths ("if", "otherwise") are recovered, built inside out. TeX's font
  families become Unicode maths alphabets (𝔼, 𝒩, 𝐱, 𝔤).
- **Numbers.** "(3)", "(4.1)", "(A.3)" at the right, or on the line below
  when the equation is too wide for both.
- **Systems.** An optimisation problem ("max … s.t. …") or a run of
  sub-numbered rows ((47a), (47b), …) is one equation, even with room between
  its rows: a label column ("max" with its variables, "s.t.") and a content
  column, aligned as on the page, with each row's own number beside it. The
  equation's `number` is the range ("47a–47h") and `row_numbers` lists each
  row's. Operators stacked in a column take their own limits, top first; a
  text-style ∑ (a short glyph) keeps its limits beside it as scripts.
- **Inline maths.** In running text, ∑ and brackets from the extension font
  are named the same way, and an accent set above a letter is joined to it
  (v̄, not "¯v").

### Words inside pictures

A chart saved as an image carries its title, legend and labels as pixels.
For a figure that is mostly one embedded picture with no text of its own,
`figure_text.py` runs text recognition on this server (RapidOCR from the
optional `ocr` extra, or Tesseract through PyMuPDF). The lines it reads become
the figure's `labels` (`labels_from: "ocr"`), and large type at the top
becomes its `title`, which names the figure when the document gives no
caption. OCR can misread, so the reader always says the words were recognised,
not copied. With no engine installed the figure is marked `labels_from:
"not_read"` and a notice says so; nothing is guessed.

### Code is text you can run

`code.py` finds listings: shaded or outlined panels whose lines are mostly in
a monospaced font, or runs of monospaced lines. Their text is rebuilt from
each character's position, so indentation and blank lines are exact, and
lines the PDF wrapped or justified are put back together. A listing cut by a
page break is joined. Printed output (a tibble, a traceback) is told apart
from code: it is monochrome where the document colours its code. The
language is guessed from the code itself.

In the reader a listing is an editor (CodeMirror): people can change it, add
lines and run it in the browser (R with webR, Python with Pyodide, JavaScript
in a worker; nothing is sent to AccessLayer's server). Edits are a copy kept
in the browser; "Changes" shows a line diff, and "Restore original" puts the
document's code back as one undoable step. The document never changes.

### Why rules and not a model for layout?

The README's rule: *deterministic extraction whenever possible; models when
semantic inference is actually required.* Typography and geometry recover
headings, order, lists and tables well for born-digital papers, at no cost,
with explainable decisions and no hallucination risk. Models are used for what
rules cannot do: describing what a figure *shows* and explaining notation.
Each rule is small and named so it can become an evaluation category.

## AI, carefully

```
pipeline ─▶ AIEnricher ─▶ ModelGateway ─▶ ModelProvider (AnthropicProvider | fake in tests)
                               ├─ cache:   sha256(task, model, prompt version, image, context)
                               ├─ registry: every call → predictions table
                               └─ failure isolation: refused/failed → None, document still ships
```

- **Opt-in twice.** The operator connects a model, and the uploader ticks a
  box that says exactly what is sent. A model is connected either on the
  Settings page (`/settings/ai`: the key is checked with Anthropic's free
  models endpoint, saved owner-only as `ai-connection.json` in the data
  folder, and never returned; changes only from localhost or with
  `ACCESSLAYER_ADMIN_TOKEN`) or by environment
  (`ACCESSLAYER_MODEL_PROVIDER=anthropic`). `ai/connection.py` decides which
  applies; `shared_gateway()` looks it up per request and per job, so a change
  takes effect without a restart.
- **Grounded.** Figure prompts include the caption, the text printed inside
  the figure, and the sentences that cite the figure. The prompt asks for
  uncertainty to be listed, not guessed past.
- **Separated.** AI output lives only in `GeneratedText` fields, which name
  the model, prompt version and prediction id. Exact content (`caption`,
  table cells, `Equation.text`) is never rewritten.
- **Structured.** Responses are validated against Pydantic schemas
  (structured outputs) before use.
- **Versioned.** Prompts live in `ai/prompts.py` with version strings. Change
  a prompt, bump the version: old outputs stay traceable and the cache won't
  serve stale answers.

### Study help in the reader

```
reader ─▶ POST /documents/{id}/explain ─▶ ModelGateway.explain ─▶ provider (cached by passage + level)
reader ─▶ POST /documents/{id}/ask     ─▶ ModelGateway.ask     ─▶ provider (+ optional web search; never cached)
reader ─▶ POST /documents/{id}/practice ─▶ ModelGateway.practice ─▶ provider (cached by passages + level)
```

- The reader picks the passage; the server takes its text and the
  surrounding section from the IR, so prompts are built from what the
  pipeline extracted, not from what a client sends.
- Highlights and notes (`/documents/{id}/annotations`) are anchored to a node
  id plus character offsets in that node's text; the quote is read from the IR.
  An empty range (0, 0) with a note is a note about that passage or section,
  with nothing highlighted.
- Practice questions are written from the passages of one section (or the
  whole paper), each sent with its node id. The model must name the passage
  that answers each question; any question naming an unknown passage is
  dropped, so every card links to real text. Cards and their review schedule
  are kept in the browser.
- References: the pipeline gathers everything under a "References" heading,
  including the entries the classifier mistook for footnotes at the foot of a
  page, puts the pieces back in page and column order, then splits entries.
  The reader matches citations ("[12]", "(Smith et al., 2020)") to entries in
  `lib/citations.ts`, only when every number or name-and-year is in the list.
- Both responses are structured (Pydantic) and shown labeled as AI-written.

## Reliability

| Failure | Handling |
|---|---|
| Not a PDF, corrupt, password-protected, too many pages | `PermanentError` → `FAILED` at once with a message saying what to do. |
| Worker crash mid-job | The lease expires; another worker reclaims the job (`attempts` + 1). |
| Unexpected exception | Retried with exponential backoff up to `max_attempts`, then `FAILED` (dead letter, retryable by hand). |
| Model timeout, refusal, malformed output | That one element has no description; the document is still delivered, with a note. |
| Document deleted while processing | The worker checks before writing and abandons the job. |
| Two workers race for a job | Conditional `UPDATE`: exactly one wins. |

Stage durations are stored in `jobs.timings_ms` and logs are JSON lines. This
is the base for the metrics and tracing planned in the README (sections 21
and 31).

## What's deliberately simple in v0.1

These are choices, each with an upgrade path. See the ADRs in [adr/](../adr/).

- **SQLite by default**, PostgreSQL by setting `ACCESSLAYER_DATABASE_URL`.
  Tables are created with `create_all`; adopt Alembic when the schema settles.
- **A DB-backed queue** instead of Redis + Celery ([ADR 002](../adr/002-job-queue.md)).
- **Local file storage** behind a `Storage` protocol ([ADR 003](../adr/003-object-storage.md)).
- **No authentication.** v0.1 is a single-user local tool. **Do not expose
  it to the internet** until auth and per-user document ownership exist.
- **One Python package, two processes** (API + worker) instead of separate
  worker services. The README's `workers/` split can happen once stages
  need different hardware (for example GPU layout models).
