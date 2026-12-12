# AccessLayer

AccessLayer turns PDFs and e-books into accessible, structured documents. It
recovers what the page layout implies (reading order, headings, tables,
equations and figures) and presents it as semantic HTML that people can read
with a screen reader, at any size and spacing, or aloud.

Supported formats: PDF, EPUB, MOBI, FB2, XPS and plain text.

## Features

- **Structure from layout.** Multi-column reading order, heading levels, lists,
  footnotes and references.
- **Tables** as real tables, with sorting and CSV export. Values are never changed.
- **Equations** rebuilt as MathML from the positions of their symbols,
  including aligned systems, with a spoken form.
- **Figures** extracted as vector SVG or the original image, with their
  caption, the sentences that cite them, and the text printed inside them
  (read with OCR when the figure is a picture).
- **Provenance.** Every figure, table and equation links back to its region
  on the original page.
- **Settings** (the gear at the top right): text size, spacing, font, color
  themes, line length, read-aloud playback speed, and the AI model.
- **Search**: find words in a document as you type ("3 of 12"), and search
  every figure you have in the Visual explorer.
- **Study tools**: highlights and notes (export to Word or PDF), editable and
  runnable code listings (Python, R, JavaScript in the browser), practice
  cards and a calculating notebook.
- **Optional AI help** (Claude), in one AI tab: explanations at a chosen
  reading level, questions about the document, figure descriptions, and
  finding a figure from a description. It's off unless
  configured, and AI text is always labeled and never replaces the original.
- **Accounts**: each user sees only their own documents.

## How it works

```
upload → parse → OCR (if needed) → layout → structure → validate → Semantic IR → reader
```

The pipeline is deterministic: structure comes from fonts and geometry, not
from a model. Its output is a typed intermediate representation (the
[Semantic IR](docs/architecture/semantic-ir.md)) in which every node records the
page and region it came from. The web app renders the IR. Documents are
processed by a background worker through a durable job queue with retries.

| Part | Stack |
|---|---|
| API, pipeline, worker | Python, FastAPI, SQLAlchemy, PyMuPDF, RapidOCR |
| Web app | Next.js, React, TypeScript |
| Tests | pytest, Playwright with axe (WCAG 2.2 AA) |
| Deployment | Docker on Render (API), Vercel (web app) |

## Running locally

Requires Python 3.11+ and Node 20+.

```bash
make setup   # Python virtualenv and npm packages
make dev     # API on :8000, web app on http://localhost:3000
make test    # API tests and browser accessibility tests
```

Settings are environment variables; see [.env.example](.env.example).

- **AI:** open **Settings** (the gear) → AI model and enter an Anthropic API
  key (its account needs credit), or set
  `ACCESSLAYER_MODEL_PROVIDER=anthropic` with `ANTHROPIC_API_KEY`.
- **Accounts:** set `ACCESSLAYER_ALLOW_SIGNUP=false` to make the server
  private, and create users with
  `services/api/.venv/bin/accesslayer-user create EMAIL`.
- **Scanned PDFs:** install Tesseract (`brew install tesseract`).

## Deployment

The API runs on Render from [render.yaml](render.yaml) (Docker, with a
persistent disk for documents and the database). The web app runs on Vercel
with Root Directory `apps/web` and `API_URL` set to the API's address. The web
app forwards `/api/*` to the API, so the session cookie is first-party.
An alternative setup for a self-managed server is in
[deploy/oracle](deploy/oracle/README.md).

## Repository

```
apps/web/          Next.js reader (routes in app/, features/, Playwright tests in e2e/)
services/api/      Python API, document pipeline, job worker and tests
benchmarks/        Annotated documents for evaluating the pipeline
deploy/            Server setup scripts
docs/              Architecture, Semantic IR, accessibility, privacy
```

## Documentation

- [Architecture](docs/architecture/README.md)
- [Semantic IR specification](docs/architecture/semantic-ir.md)
- [Accessibility decisions and testing](docs/accessibility/README.md)
- [Privacy and security](docs/privacy.md)
- [Evaluation](docs/research/evaluation.md)
- [Design decisions](docs/adr/)
- [Contributing](CONTRIBUTING.md)
