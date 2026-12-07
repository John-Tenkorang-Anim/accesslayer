# AccessLayer

> **An accessibility transformation and intelligence layer for digital academic content.**
> 

AccessLayer takes digital material that is difficult to use with assistive technology—starting with academic PDFs—and reconstructs it into a structured, navigable, accessible representation. The goal is not to merely summarize a document or generate alt text. The goal is to understand the document’s structure well enough to render useful interfaces for different access needs while preserving the original meaning.

**Start here:** [Quick start](#quick-start) · [What works today](#what-works-today) · [How it works](#how-it-works-in-one-minute) · [Repository map](#repository-map) · [Project plan](#project-plan)

---

## Quick start

You need Python 3.11+ and Node 20+.

```bash
make setup   # install the API (Python venv) and the web app (npm)
make dev     # API on http://localhost:8000, reader on http://localhost:3000
```

Open **http://localhost:3000**, choose a document (PDF, EPUB, MOBI, FB2, XPS or
plain text), and select **Open in AccessLayer**.
When it's ready, select **Open the document**. (Port 8000 is the API the app talks
to; opening it in a browser only shows a short "this is the API" page.)

Other commands: `make test` (all tests, including browser accessibility checks),
`make lint`, `make bench` (score the pipeline), `make help`.

### Optional: AI help (explanations, questions, figure descriptions)

Off by default. The easiest way to turn it on: open **Settings** in the app
and paste an Anthropic API key. AccessLayer checks it with Anthropic (a free
request), keeps it on the server only (never sent back to a page), and uses it
at once. Changes are accepted only from the computer running the API, unless
you set `ACCESSLAYER_ADMIN_TOKEN`.

Or configure the server: copy `.env.example` to `.env` and set
`ACCESSLAYER_MODEL_PROVIDER=anthropic`, with credentials from `ant auth login`
(or `ANTHROPIC_API_KEY`). Then:

- In the reader, **Explain** rewrites any passage, figure or table at the
  reading level you pick (Grade 1, Grade 5, High school, University), and
  **Ask** answers questions about the document, optionally checking the web
  (turn that off with `ACCESSLAYER_AI_WEB_SEARCH=false`).
- Uploaders see a checkbox, unchecked by default, to describe figures and
  equations with Claude while the document is processed.

What is sent for each feature is listed in [docs/privacy.md](docs/privacy.md).

### Accounts

Each person signs in, and sees only their own documents. The first account
created on a server also gets the documents uploaded before accounts existed.
To keep a server private, set `ACCESSLAYER_ALLOW_SIGNUP=false` and create
accounts from the command line:

```sh
cd services/api && .venv/bin/accesslayer-user create you@example.org
```

### Deploying

The API (with its document worker) goes on Render and the web app on Vercel.
The browser talks only to the web app, which forwards `/api/...` to the API,
so the sign-in cookie belongs to the web app's site.

**API on Render.** The repository has a blueprint (`render.yaml`) and a
`Dockerfile` for the API.

1. In Render: **New → Blueprint**, pick this repository, and apply. It creates
   `accesslayer-api` on the Standard plan (2 GB of memory, which text
   recognition needs) with a 10 GB disk for documents and the database. It asks
   for `ACCESSLAYER_WEB_URL`: leave it empty for now.
2. When it is live, open `https://<service>.onrender.com/health`: it says
   `{"status":"ok"}`.
3. Sign-up is off. Create your account in the service's **Shell** tab:
   `accesslayer-user create you@example.org`.
4. The admin token for the Settings page is under **Environment**
   (`ACCESSLAYER_ADMIN_TOKEN`).

**Web app on Vercel.** Import the repository with **Root Directory**
`apps/web`, and set `API_URL` to the Render address (no slash at the end).
It is read while the site is built, so redeploy after changing it. Then put
the Vercel address in Render's `ACCESSLAYER_WEB_URL`.

To let anyone sign up, set `ACCESSLAYER_ALLOW_SIGNUP` to `true` on Render.
For a free alternative to Render (an Oracle Cloud "Always Free" server), see
[deploy/oracle/README.md](deploy/oracle/README.md).

### Optional: scanned PDFs

Install Tesseract (`brew install tesseract`) and scanned pages are read with
OCR. Without it, the reader says clearly which pages could not be read.

---

## What works today

Progress against the [semester definition of done](#49-semester-definition-of-done):

| # | A user can… | Status |
|---|---|---|
| 1 | Open the deployed web application | Ready to deploy: accounts keep each person's documents private (see [Deploying](#deploying)) |
| 2 | Upload a supported academic PDF | ✅ |
| 3 | Receive asynchronous processing status | ✅ Real pipeline stages, no fake percentages |
| 4 | Open the transformed document | ✅ |
| 5 | Navigate meaningful headings with keyboard / screen reader | ✅ Numbered and typographic headings, levels repaired |
| 6 | Read paragraphs in a sensible order | ✅ Recursive XY-cut for columns; split paragraphs rejoined |
| 7 | Navigate supported tables semantically | ✅ Ruled tables, as a grid or row by row; values exact |
| 8 | Access useful descriptions for supported figures | ✅ Caption + text inside the figure; opt-in AI description, labeled |
| 9 | Access exact equations | ✅ Exact text + spoken form; opt-in AI LaTeX/MathML and explanation |
| 10 | Jump from transformed content to the original | ✅ "View original" on every figure, table and equation; optional per-paragraph links |
| 11 | Give feedback on problematic transformations | ✅ Stored with the model and prompt version |
| 12 | Delete their document | ✅ Removes everything |

| | The team can… | Status |
|---|---|---|
| 1 | Reproduce benchmark results | ✅ `make bench`; corpus still to be collected |
| 2 | Identify which model/version produced an output | ✅ `predictions` table, shown in the reader |
| 3 | Observe job failures and latency | Partly: per-stage timings and JSON logs; no metrics dashboard yet |
| 4 | Retry failed jobs safely | ✅ Automatic backoff for transient errors; manual retry |
| 5 | Deploy reproducibly | Not yet: CI runs; deployment config to come |

Beyond the plan, the reader is also a place to study:

- **Highlights and notes** on any words (select them, or use the ••• button
  beside a paragraph), saved with the document and exportable as Markdown.
- **Figures drawn from the PDF itself** (vector SVG or the embedded image),
  sharp at any zoom, with a zoomable full-screen view.
- **Tables you can work with:** sort columns, see totals and averages,
  download as CSV, send a column to the workspace.
- **Workspace:** a scratchpad that calculates line by line (variables, units,
  statistics), saved per document in the browser.
- **Books and other text:** EPUB, MOBI, FB2, XPS and plain text are laid out
  and read through the same pipeline.

Known limits are listed in [docs/accessibility/README.md](docs/accessibility/README.md#known-gaps-v01).
The AI path is tested with a fake model; check it with real credentials before relying on it.

---

## How it works, in one minute

```
 PDF ──▶ PARSING ──▶ OCR (if needed) ──▶ LAYOUT ──▶ SEMANTIC_PROCESSING ──▶ VALIDATING ──▶ Semantic IR ──▶ Reader
         text, fonts,                     headers/    reading order,          integrity +        JSON with        semantic HTML,
         positions                        footers,    headings, lists,        accessibility      provenance on    reading settings
                                          tables,     captions, equations,    findings           every node
                                          figures     opt-in AI descriptions
```

- **Deterministic first.** Layout, order and structure come from fonts and
  geometry: explainable, free, and no hallucinations. AI is used only to
  describe what figures show and explain notation, and only when asked.
- **The IR is the contract.** The pipeline writes it; the reader renders it.
  Every node knows which page and region it came from.
  Spec: [docs/architecture/semantic-ir.md](docs/architecture/semantic-ir.md).
- **Exact content is sacred.** AI text sits beside the original, labeled with
  the model that wrote it. It never replaces table values, captions or equations.
- **Built for failure.** A durable job queue with leases, retries and
  plain-language errors. One failed figure never fails a document.

Details: [docs/architecture/README.md](docs/architecture/README.md).

---

## Repository map

```
apps/
  web/                         Next.js accessible reader
    app/                       Routes: landing, workspace, reader, figure explorer, preferences
    features/
      reader/                  How each IR node type is rendered; study tools
      upload/                  Upload form and processing status
      preferences/             Reading preferences
    components/                Shared pieces (brand, icons, buttons)
    lib/                       API client, IR types, reading preferences
    e2e/                       Playwright + axe accessibility tests
services/
  api/                         Python: API, pipeline, worker
    accesslayer/
      ir/                      Semantic IR schema + validator      ← start here
      pipeline/                PDF → IR (run.py calls the stages in order)
      ai/                      Model gateway, prompts, Claude provider
      jobs/                    Durable queue + worker
      api/                     HTTP endpoints (list at the top of routes.py)
      evaluation/              Metrics + benchmark runner
    tests/                     pytest; PDFs are generated in pdf_factory.py
benchmarks/
  accessbench/                 Annotated PDFs for measuring the pipeline
docs/
  architecture/                Architecture, Semantic IR spec
  accessibility/               Design decisions, testing checklist
  research/                    Evaluation
  adr/                         Decision records
  privacy.md
```

| Document | What it covers |
|---|---|
| [docs/architecture/README.md](docs/architecture/README.md) | Components, pipeline stages, AI design, reliability |
| [docs/architecture/semantic-ir.md](docs/architecture/semantic-ir.md) | The IR format, field by field |
| [docs/accessibility/README.md](docs/accessibility/README.md) | Design decisions, automated tests, manual testing checklist |
| [docs/privacy.md](docs/privacy.md) | What is stored, what is sent to AI, what's still needed |
| [docs/research/evaluation.md](docs/research/evaluation.md) | Metrics, benchmark format, what to build next |
| [docs/adr/](docs/adr/) | Why the IR, queue, storage and model gateway look the way they do |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Setup, where to change what, checks before a PR |

---

# Project plan

The rest of this README is the original design and semester plan that the code
above implements.

---

## 1. The Problem

Students routinely receive content as:

- poorly tagged PDFs
- scanned readings
- papers with broken reading order
- multi-column documents
- inaccessible tables
- equations that screen readers cannot interpret well
- charts and diagrams with little or no description
- lecture notes exported from tools that lose semantic structure

A document can look perfectly readable visually while its underlying representation is extremely difficult to navigate using a screen reader, keyboard, magnification, or other assistive technology.

The first AccessLayer question is intentionally narrow:

> **Can we transform an inaccessible academic PDF into a useful semantic representation from which genuinely accessible interfaces can be generated?**
> 

This is narrower and more testable than trying to “make the web accessible with AI.”

---

## 2. Product Principle

AccessLayer should not assume that all accessibility needs are the same.

Instead:

```
                 Original Document
                         |
                         v
                Document Understanding
                         |
                         v
                 Semantic Document IR
                         |
        +----------------+----------------+
        |                |                |
        v                v                v
 Screen-reader      Low-vision       Structured /
 representation     representation   reduced-complexity
                                      representation
```

The **semantic intermediate representation (IR)** is the center of the system.

The original document is parsed once. Different renderers can then consume the same semantic representation.

This is similar to a compiler:

```
Source Code -> AST / IR -> Target Program

PDF -> Semantic IR -> Accessible Interface
```

That analogy should influence the architecture.

---

## 3. What AccessLayer Is NOT

For the first semester, AccessLayer is **not**:

- a generic chatbot
- a PDF summarizer
- a replacement for screen readers
- an accessibility certification service
- an automated claim that a document is WCAG-compliant
- a system that guesses someone’s disability
- a browser extension for every website
- a PowerPoint/Word/video accessibility platform
- a fully autonomous remediation system

The MVP does one thing well:

> **Academic PDF -> structured accessible web document.**
> 

---

# 4. Initial User

The first user is a student who receives an academic PDF that is difficult to navigate with their assistive technology.

Example input:

```
research-paper.pdf

Page 1
  Title
  Authors
  Abstract

Page 2
  two columns
  Figure 1
  equation

Page 3
  table
  footnotes
```

The original PDF may expose text internally as something closer to:

```
Title Abstract column2-line7 Figure
column1-line1 equation column2-line8
...
```

AccessLayer attempts to recover:

```
Document
|
+-- Title
+-- Authors
+-- Abstract
+-- Section 1
|   +-- Paragraph
|   +-- Paragraph
|   +-- Figure
|       +-- Caption
|       +-- Description
|
+-- Section 2
|   +-- Equation
|       +-- expression
|       +-- variables
|
+-- Table
    +-- Caption
    +-- Headers
    +-- Rows
```

---

# 5. Core User Experience

## Upload

The user uploads a PDF.

```
+--------------------------------------+
|                                      |
|       Drop an academic PDF           |
|                                      |
|     or choose a document             |
|                                      |
+--------------------------------------+
```

The system begins asynchronous processing.

```
Reading document
        |
Detecting layout
        |
Recovering structure
        |
Understanding figures
        |
Processing equations
        |
Checking accessibility structure
```

Do not show fake progress percentages unless they correspond to real pipeline progress.

---

## Accessible Reader

Example:

```
ACCESSLAYER

Distributed Machine Learning Systems

Contents

1. Introduction
2. Data Parallelism
3. Model Parallelism
4. Communication Costs
5. Experiments

---------------------------------------

2. Data Parallelism

Data parallel training maintains a copy...

FIGURE 3

GPU communication architecture

[Describe figure]
[Explore relationships]
[View original figure]

---------------------------------------

EQUATION 4

T = C + alpha N + beta M

[Read expression]
[Explain symbols]
[View original equation]
```

The accessible reader should be a first-class product, not a debug view of extracted text.

---

# 6. Accessibility Is a System Requirement

If AccessLayer itself is inaccessible, the project has failed.

The application should be designed for:

- keyboard-only navigation
- screen readers
- text scaling
- responsive reflow
- strong contrast
- visible focus states
- semantic HTML
- meaningful heading hierarchy
- skip links
- reduced-motion preferences
- predictable focus behavior
- accessible form validation
- correctly labeled controls

Use ARIA when native HTML semantics are insufficient, not as a replacement for semantic HTML.

Testing should include real assistive technologies where possible.

Potential testing environments include:

- VoiceOver on macOS/iOS
- NVDA on Windows
- browser keyboard navigation
- browser zoom / text scaling

---

# 7. The Semantic Intermediate Representation

This is potentially AccessLayer’s most important technical contribution.

Start with a JSON representation.

Example:

```json
{
  "document_id": "doc_123",
  "title": "Distributed Machine Learning",
  "language": "en",
  "nodes": [
    {
      "id": "n1",
      "type": "heading",
      "level": 1,
      "text": "Introduction"
    },
    {
      "id": "n2",
      "type": "paragraph",
      "text": "Distributed training..."
    },
    {
      "id": "n3",
      "type": "figure",
      "caption": "Figure 1: Training architecture",
      "description": "...",
      "source_page": 3
    }
  ]
}
```

Eventually support richer relationships:

```
Node
|
+-- identity
+-- semantic type
+-- content
+-- source location
+-- confidence
+-- parent
+-- children
+-- relationships
+-- accessibility metadata
```

Possible node types:

```
Document
Section
Heading
Paragraph
List
ListItem
Quote
CodeBlock
Figure
Caption
Table
TableRow
TableCell
Equation
Footnote
Citation
PageBreak
```

The IR should preserve provenance so users can always return to the original document region.

---

# 8. High-Level Architecture

```
                         WEB CLIENT
                       Next.js / React
                             |
                             v
                         API LAYER
                        FastAPI / Go
                             |
            +----------------+----------------+
            |                                 |
            v                                 v
      PostgreSQL                        Object Storage
                                             |
                                             v
                                      Original PDFs

                             |
                             v
                         JOB QUEUE
                             |
         +-------------------+-------------------+
         |                   |                   |
         v                   v                   v
    PDF Parser         Layout Worker       Vision Worker
         |                   |                   |
         +-------------------+-------------------+
                             |
                             v
                      Semantic Builder
                             |
                             v
                       Validation Layer
                             |
                             v
                       Semantic Document
                             |
                             v
                         Renderer
```

---

# 9. Recommended Technology Stack

Do **not** force Rust into the project merely to say the project uses Rust.

Choose technology according to the component.

## Frontend

### Next.js + TypeScript + React

Recommended because:

- excellent web ecosystem
- strong TypeScript support
- accessible component ecosystem
- server/client rendering options
- straightforward deployment
- good fit for a polished document reader

Use semantic HTML before component abstraction.

Possible supporting tools:

- Tailwind CSS
- Playwright
- axe-core
- Storybook later if useful

---

## Primary API

### FastAPI initially

Python is the most practical first choice because the document/ML ecosystem is heavily Python-based.

Use it for:

```
authentication boundary
upload creation
job submission
document metadata
reader APIs
feedback
model endpoints initially
```

Later, if infrastructure demands justify it, selected services can move to Go or Rust.

---

## ML / Document Processing

### Python

Likely tools to investigate:

- PyMuPDF
- pdfplumber
- pypdf
- Docling
- Unstructured
- OCR when necessary
- Hugging Face Transformers
- PyTorch
- vision-language models

Do not commit to one extraction framework before benchmarking it against your document set.

---

## Database

### PostgreSQL

Store:

```
users
documents
jobs
semantic nodes
processing metadata
model versions
feedback
evaluations
```

Initially, the full IR can also be stored as JSONB while the schema evolves.

---

## Object Storage

Development:

```
MinIO
```

Production:

```
S3-compatible storage
```

Store:

- original PDF
- page images
- cropped figures
- intermediate artifacts
- model outputs where appropriate

---

## Queue

Start with something simple and proven.

Options:

```
Redis + Celery
Redis + Dramatiq
```

Later investigate:

```
NATS
Kafka / Redpanda
```

only when the scale or learning objective justifies them.

---

## Rust

Rust is optional but could become valuable later for:

```
high-performance PDF preprocessing
local/offline processing agent
streaming document conversion
secure sandboxed workers
CLI tooling
resource-constrained inference
```

A strong architecture does not require every service to use the same language.

A realistic mature system might use:

```
TypeScript -> frontend
Python     -> ML/document workers
Go/Rust    -> selected infrastructure services
SQL        -> persistence
```

---

# 10. Processing Pipeline

## Stage 1 — Upload

```
Browser
  |
  v
POST /documents
  |
  +--> create document record
  |
  +--> upload PDF
  |
  +--> enqueue processing job
```

Return immediately.

Do not make the HTTP request wait for document processing.

---

## Stage 2 — Basic PDF Analysis

Determine:

```
page count
embedded text availability
page dimensions
font metadata
images
text blocks
coordinates
rotation
```

Classify roughly:

```
native digital PDF
scanned PDF
mixed PDF
```

---

## Stage 3 — OCR

Only perform OCR when required.

Pipeline:

```
page image
    |
    v
OCR
    |
    v
text + coordinates + confidence
```

Store confidence values.

Never silently present uncertain OCR as guaranteed correct.

---

## Stage 4 — Layout Understanding

Recover:

```
columns
headings
paragraphs
figures
captions
tables
equations
footnotes
references
```

This is a major ML/document-understanding component.

---

## Stage 5 — Reading Order

This is one of the most important accessibility tasks.

For example:

```
VISUAL PAGE

Column A             Column B
A1                   B1
A2                   B2
A3                   B3

BAD EXTRACTION
A1 B1 A2 B2 A3 B3

CORRECT READING ORDER
A1 A2 A3 B1 B2 B3
```

Build an explicit reading-order graph rather than trusting raw PDF text order.

---

# 11. Tables

Tables are a serious accessibility problem and should receive dedicated treatment.

Input:

```
| Model | Accuracy | Latency |
| A     | 91%      | 12 ms   |
| B     | 94%      | 30 ms   |
```

Semantic representation:

```
Table
|
+-- Header: Model
+-- Header: Accuracy
+-- Header: Latency
|
+-- Row
|   +-- A
|   +-- 91%
|   +-- 12 ms
|
+-- Row
    +-- B
    +-- 94%
    +-- 30 ms
```

Reader features could include:

- correct HTML table rendering
- row/column header associations
- keyboard navigation
- optional linearized representation
- concise table overview
- natural-language questions later

The model must not modify values while attempting to make a table easier to understand.

---

# 12. Figures and Diagrams

Do not stop at generic captions such as:

> “A graph showing some lines.”
> 

The system should attempt to identify:

```
figure type
axes
legend
variables
important relationships
caption context
nearby textual references
```

Potential representation:

```
Figure
|
+-- original image
+-- original caption
+-- concise description
+-- detailed description
+-- extracted labels
+-- document context
```

A multimodal model can help generate descriptions, but hallucination is particularly dangerous here.

Descriptions should be grounded in:

```
image
+
caption
+
nearby text
+
extracted labels
```

Expose uncertainty when appropriate.

---

# 13. Equations

Equations should not simply become images.

Example:

```
L = - sum y log(p)
```

Possible representations:

```
LaTeX
MathML
spoken representation
symbol definitions
```

The interface could provide:

```
[Read equation]
[Explain notation]
[Show original]
```

Do not let an LLM’s explanation replace the exact mathematical expression.

Preserve both.

---

# 14. AI Architecture

AccessLayer should use AI where uncertainty or semantic understanding requires it, not everywhere.

Example routing:

```
                       DOCUMENT ELEMENT
                              |
                +-------------+-------------+
                |                           |
           deterministic                 semantic
              parser                    reasoning
                |                           |
                v                           v
        text/font/position          multimodal / LLM
                |                           |
                +-------------+-------------+
                              |
                              v
                         validated IR
```

Rule:

> **Use deterministic extraction whenever possible; use models when semantic inference is actually required.**
> 

---

# 15. Model Gateway

Do not hard-code model calls throughout the application.

Create an internal model interface.

```python
class ModelProvider:
    async def describe_figure(...):
        ...

    async def classify_block(...):
        ...

    async def explain_equation(...):
        ...
```

Then implementations can use:

```
hosted model
local model
open-source VLM
specialized layout model
```

This teaches real AI infrastructure principles.

---

# 16. Model Registry

Track every prediction with:

```
model name
model version
prompt/template version
input artifact
output
latency
token/compute cost
confidence where available
timestamp
```

Eventually:

```
             Model Registry
                   |
        +----------+----------+
        |          |          |
        v          v          v
      Layout     Figure    Equation
       v2          v3         v1
        |          |          |
        +----------+----------+
                   |
                   v
             Processing Jobs
```

This is where AccessLayer becomes an AI systems project rather than an API wrapper.

---

# 17. Evaluation Infrastructure

This should be built early, not after the model pipeline.

Create an evaluation dataset of academic PDFs.

Include:

```
single-column papers
multi-column papers
scanned readings
figure-heavy papers
table-heavy papers
math-heavy papers
lecture notes
poor-quality PDFs
```

Annotate subsets manually.

---

## Reading Order

Measure whether extracted elements appear in the correct semantic order.

Possible metrics:

- pairwise ordering accuracy
- sequence edit distance
- human review

---

## Heading Structure

Evaluate:

```
heading detection
heading level
section boundaries
```

---

## Tables

Evaluate:

```
cell extraction
row detection
column detection
header associations
value preservation
```

---

## Figures

Automatic metrics alone are insufficient.

Evaluate descriptions for:

```
correctness
coverage
usefulness
hallucination
```

Human evaluation should play a major role.

---

## User Evaluation

Eventually measure tasks such as:

```
Find Section 4.

Locate the main result in Table 2.

Determine what Figure 3 demonstrates.

Navigate to Equation 7.

Return to the paragraph that references Figure 3.
```

Compare:

```
original PDF
vs.
AccessLayer representation
```

Measure:

```
task completion
time
errors
navigation effort
subjective usefulness
```

Do not make accessibility claims solely from automated metrics.

---

# 18. Human Feedback Loop

Every transformed element should eventually support feedback.

Example:

```
Figure 4 description

Was this useful?

[Yes]
[Partially]
[No]

Problem:
[Incorrect]
[Missing information]
[Too verbose]
[Other]
```

Store feedback with:

```
document
node
model version
output version
feedback
```

This becomes extremely valuable evaluation data.

---

# 19. Infrastructure Architecture

As the project matures:

```
                         USERS
                           |
                           v
                      CDN / Web App
                           |
                           v
                        API Gateway
                           |
               +-----------+-----------+
               |                       |
               v                       v
          Document API              Auth
               |
               v
            Job Queue
               |
      +--------+--------+----------------+
      |                 |                |
      v                 v                v
 PDF Worker       Layout Worker     Vision Worker
      |                 |                |
      +--------+--------+----------------+
               |
               v
        Semantic IR Builder
               |
               v
        Accessibility Checks
               |
               v
            Database
               |
               v
             Reader
```

---

# 20. Reliability Engineering

Document processing will fail.

Design for it.

Possible failures:

```
corrupt PDF
password-protected PDF
worker crash
OCR timeout
model timeout
provider rate limit
malformed model output
unsupported font
huge document
network failure
storage failure
```

Jobs should have explicit states:

```
QUEUED
PARSING
OCR
LAYOUT
SEMANTIC_PROCESSING
VALIDATING
READY
FAILED
```

Implement:

```
retry policy
exponential backoff
idempotent workers
dead-letter queue
failure reason
partial recovery
```

This is excellent backend/distributed-systems practice.

---

# 21. Observability

Instrument the system from early development.

Track:

```
request latency
job duration
queue depth
worker utilization
model latency
model failures
OCR failures
cost per document
pages processed / minute
job retry rate
```

Tracing should eventually allow:

```
Document Upload
      |
      +-- Parse       1.2s
      |
      +-- OCR        13.4s
      |
      +-- Layout      4.8s
      |
      +-- Figures    11.7s
      |
      +-- IR Build    0.8s
      |
      +-- Validate    0.4s
```

Possible stack:

```
OpenTelemetry
Prometheus
Grafana
structured logs
```

---

# 22. Caching

AI processing can become expensive.

Cache by content hash where appropriate.

```
SHA256(figure + context + model_version + prompt_version)
```

If identical work has already been completed:

```
cache hit -> return result
```

This teaches AI-inference cost engineering.

---

# 23. Security and Privacy

Documents can contain private academic or personal information.

Treat privacy as architecture, not a later feature.

Requirements:

- TLS in production
- encryption at rest where appropriate
- strict object access controls
- signed/expiring file access
- no public storage buckets
- input validation
- PDF parsing sandbox where possible
- file-size limits
- malware considerations
- secure secret management
- clear retention/deletion policy

Do not use uploaded documents for model training without explicit informed permission.

---

# 24. Local / Privacy-Preserving Mode — Future Direction

A compelling later feature is:

```
PDF
 |
 v
Local AccessLayer
 |
 +-- parsing
 +-- OCR
 +-- structure
 +-- selected local models
 |
 v
Accessible document
```

No document leaves the device.

This could eventually justify Rust/native components, local models, ONNX/Core ML, and an offline desktop/mobile architecture.

Do not attempt this in the first semester.

---

# 25. Cornell Collaboration Strategy

The project should be shaped **with** people who understand assistive technology rather than built entirely from assumptions.

Potential Cornell conversations include:

- Student Disability Services / assistive technology staff
- Cornell digital accessibility specialists
- students who use assistive technologies
- faculty working in accessibility/HCI
- library accessibility staff
- instructors who create course PDFs

The first conversations should not be sales pitches.

Ask questions such as:

1. What types of course documents consistently cause problems?
2. What does remediation currently require?
3. Which problems are hardest for current assistive technologies?
4. Which problems should AccessLayer **not** attempt to automate?
5. How should uncertain AI-generated descriptions be presented?
6. What would make an experimental system genuinely useful?
7. What privacy constraints matter for course materials?
8. What tasks should be used to evaluate the system?

Do not ask students to disclose diagnoses. Focus on workflows, barriers, tools, and desired interactions.

---

# 26. Semester Roadmap

Assume approximately 14 weeks.

## Week 1 — Problem Discovery

Learn:

- digital accessibility fundamentals
- semantic HTML
- screen-reader basics
- accessible document structure

Do:

- talk to Cornell accessibility/assistive-technology stakeholders
- collect example problematic academic PDFs
- document recurring failure modes

Deliverable:

```
problem-study.md
```

---

## Week 2 — Evaluation Corpus

Create a controlled document corpus.

Target approximately 30–50 documents initially.

Categorize:

```
simple
multi-column
scanned
tables
figures
math
mixed
```

Create a benchmark schema.

Deliverable:

```
accesslayer-bench/
```

---

## Week 3 — PDF Baseline

Implement:

```
upload
PDF storage
text extraction
page rendering
metadata extraction
```

Build a crude reader.

No AI yet.

Deliverable:

```
PDF -> extracted web page
```

---

## Week 4 — Semantic IR v0

Design and implement:

```
Document
Heading
Paragraph
List
Figure
Table
Equation
```

Create IR validator.

Deliverable:

```
PDF -> IR JSON
```

---

## Week 5 — Layout + Reading Order

Implement baseline layout reconstruction.

Evaluate against manually annotated documents.

Deliverable:

```
reading-order benchmark
```

---

## Week 6 — Accessible Reader v1

Build the real frontend.

Must support:

```
keyboard navigation
screen reader
heading navigation
reflow
text resizing
focus visibility
skip navigation
```

Run axe/playwright checks.

Then manually test.

---

## Week 7 — Tables

Implement:

```
table detection
structure extraction
semantic HTML table
linearized view
```

Evaluate value preservation and header relationships.

---

## Week 8 — Figures

Implement:

```
figure extraction
caption association
multimodal description
original/description toggle
```

Create figure-description evaluation set.

---

## Week 9 — Equations

Implement:

```
equation detection
exact representation
MathML/LaTeX path
spoken representation
optional explanation
```

Keep exact math separate from generated explanation.

---

## Week 10 — Async Infrastructure

Move expensive processing into workers.

Build:

```
queue
workers
job state
retries
idempotency
failure handling
```

This week is heavily backend-focused.

---

## Week 11 — AI Infrastructure

Implement:

```
model gateway
model versions
prompt versions
prediction logging
caching
latency tracking
cost tracking
```

Add evaluation jobs.

---

## Week 12 — Accessibility Evaluation

Run structured evaluations.

Test:

```
screen reader navigation
keyboard navigation
heading discovery
figure interpretation
table navigation
equation access
```

Collect qualitative feedback if approved/appropriate.

Fix the biggest failures rather than adding features.

---

## Week 13 — Reliability + Deployment

Add:

```
OpenTelemetry
structured logging
metrics
health checks
rate limiting
secure uploads
CI/CD
```

Deploy publicly or to a controlled Cornell testing environment as appropriate.

---

## Week 14 — Results + Release

Produce:

```
AccessLayer v0.1
AccessLayer Bench v0.1
technical report
architecture documentation
evaluation results
demo video
open-source repository
```

Document failures honestly.

---

# 27. Repository Structure

```
accesslayer/
|
+-- apps/
|   +-- web/
|   +-- api/
|
+-- workers/
|   +-- parser/
|   +-- ocr/
|   +-- layout/
|   +-- vision/
|   +-- semantic/
|
+-- packages/
|   +-- ir/
|   +-- evaluation/
|   +-- model-gateway/
|   +-- accessibility/
|
+-- infrastructure/
|   +-- docker/
|   +-- terraform/          # later
|   +-- monitoring/
|
+-- benchmarks/
|   +-- documents/
|   +-- annotations/
|   +-- evaluations/
|
+-- tests/
|
+-- docs/
|   +-- architecture.md
|   +-- accessibility.md
|   +-- privacy.md
|   +-- evaluation.md
|   +-- adr/
|
+-- docker-compose.yml
+-- README.md
```

Do not create every directory on day one. Let the repository grow with the architecture.

---

# 28. Local Development

Eventually:

```bash
docker compose up
```

should start:

```
PostgreSQL
Redis
MinIO
API
workers
web frontend
```

Development workflow:

```
upload PDF
    |
    v
local MinIO
    |
    v
Redis job
    |
    v
Python worker
    |
    v
PostgreSQL
    |
    v
Next.js reader
```

---

# 29. Testing Strategy

## Unit Tests

Examples:

```
IR validation
reading-order utilities
file validation
model response parsing
table transformations
```

## Integration Tests

```
upload -> queue
queue -> worker
worker -> IR
IR -> API
API -> reader
```

## Accessibility Tests

Automated:

```
axe-core
Playwright
HTML validation
```

Manual:

```
keyboard-only
VoiceOver
NVDA where available
zoom
text scaling
reduced motion
```

Automated accessibility testing is not sufficient by itself.

## Failure Tests

Inject:

```
worker crash
model timeout
Redis unavailable
bad PDF
malformed model response
storage failure
```

Confirm graceful recovery.

---

# 30. Benchmarking

AccessLayer should ship with a reproducible benchmark.

Possible command:

```bash
accesslayer benchmark run --suite academic-pdf-v1
```

Output:

```
Documents:              50
Pages:                 683

Reading-order accuracy: ...
Heading F1:             ...
Table structure:        ...
Figure human rating:    ...
Equation accuracy:      ...

Median processing time: ...
P95 processing time:    ...
Average model cost:     ...
```

Never fabricate these values in the README. Publish measured results.

---

# 31. Engineering Metrics

Track two categories.

## Product / Accessibility

```
task completion
navigation time
reading-order correctness
table correctness
figure-description usefulness
equation correctness
user feedback
```

## Infrastructure

```
P50/P95 API latency
processing latency per page
queue wait time
worker utilization
failure rate
retry rate
model latency
model cost per document
cache hit rate
```

The project succeeds only if both sides improve.

---

# 32. AI Failure Modes

Explicitly investigate:

### Hallucinated figure descriptions

Model invents a trend not shown in the chart.

### Incorrect equations

OCR changes:

```
x_i
```

into:

```
x_1
```

### Table corruption

Rows/columns become misaligned.

### Reading-order failure

Two columns are interleaved.

### Heading hallucination

Visual formatting is incorrectly interpreted as hierarchy.

### Overconfident output

System hides uncertainty.

These failures should become evaluation categories.

---

# 33. Explainability and Provenance

Every generated element should be traceable back to its source.

Example:

```
Figure description
        |
        +--> Page 8
        +--> Bounding box
        +--> Original caption
        +--> Model v3
        +--> Confidence / validation metadata
```

A user should be able to choose:

```
View original
```

whenever transformation could have changed interpretation.

---

# 34. Progressive Enhancement

AccessLayer’s output should remain useful without JavaScript where practical.

Core document structure should be real HTML:

```html
<h1>
<h2>
<p>
<figure>
<figcaption>
<table>
<math>
```

Do not render the entire reader as inaccessible canvas elements or visually styled `div`s.

---

# 35. Future: Browser Extension

Once the document pipeline works:

```
Browser Extension
       |
       v
Detect inaccessible document
       |
       v
Open with AccessLayer
```

Not semester-one scope.

---

# 36. Future: LMS Integration

Potential integrations:

```
Canvas
Moodle
Blackboard
Google Classroom
```

Possible workflow:

```
Instructor uploads PDF
        |
        v
AccessLayer analyzes it
        |
        v
Accessibility issues found
        |
        v
Instructor previews accessible version
        |
        v
Students receive accessible representation
```

This changes AccessLayer from remediation after the fact to accessibility infrastructure.

---

# 37. Future: Author Mode

Eventually help document creators fix the source rather than only transforming it.

Example:

```
Accessibility Review

Page 4

! Figure has no useful description
! Table header association uncertain
! Reading order likely incorrect
! Heading hierarchy skips H2 -> H4

[Review]
```

The human author remains responsible for approving semantic corrections.

---

# 38. Future: APIs

AccessLayer could eventually become infrastructure used by other products.

Example:

```
POST /v1/documents
GET  /v1/documents/{id}/semantic
GET  /v1/documents/{id}/accessible-html
GET  /v1/documents/{id}/issues
```

Then:

```
universities
publishers
libraries
LMS platforms
research repositories
companies
```

could build on top of the accessibility layer.

---

# 39. Future: Multimodal Content

After PDFs are excellent:

```
PowerPoint
Word
web pages
images
video
interactive charts
```

Do not expand until the PDF benchmark demonstrates that the core approach works.

---

# 40. Future: Personalization

Avoid profiles such as:

```
blind mode
ADHD mode
dyslexia mode
```

People and accessibility needs are more nuanced.

Prefer user-controlled capabilities:

```
more concise descriptions
more detailed descriptions
larger text
higher contrast
reduced visual complexity
keyboard-first controls
spoken equations
linearized tables
hide decorative content
```

Users choose what helps them.

---

# 41. Research Directions

AccessLayer could lead to several serious research questions.

## Semantic Reconstruction

> How accurately can multimodal models reconstruct document semantics from visually structured but semantically inaccessible PDFs?
> 

## Accessibility-Aware Document IR

> What information should an intermediate representation preserve to support multiple accessible renderings without losing meaning?
> 

## Grounded Figure Description

> Can figure descriptions grounded jointly in image, caption, nearby text and document structure reduce hallucinations while improving usefulness?
> 

## Adaptive Representation

> Can one semantic document representation support different user-controlled accessibility transformations without reprocessing the original document?
> 

## Model Evaluation

> How should AI-generated accessibility transformations be evaluated when automatic metrics do not adequately measure usefulness?
> 

---

# 42. The Infrastructure Learning Path

AccessLayer should deliberately teach systems engineering.

### Stage 1

```
single API
single worker
PostgreSQL
local files
```

Learn:

```
HTTP
APIs
SQL
async jobs
Docker
```

### Stage 2

```
object storage
Redis
multiple workers
```

Learn:

```
queues
retries
idempotency
concurrency
```

### Stage 3

```
multiple model workers
model gateway
caching
observability
```

Learn:

```
AI inference infrastructure
model lifecycle
cost optimization
tracing
```

### Stage 4

```
cloud deployment
autoscaling
worker pools
```

Learn:

```
cloud infrastructure
containers
horizontal scaling
resource allocation
```

### Stage 5

```
CPU worker pool
GPU worker pool
priority queue
scheduler
```

Learn:

```
AI workload scheduling
backpressure
resource-aware routing
```

Do not jump directly to Stage 5.

---

# 43. Example Model Scheduling Problem

Later, jobs may require different resources.

```
PDF parsing       CPU
OCR               CPU/GPU
layout model      GPU
VLM description   GPU/API
IR validation     CPU
```

The scheduler could eventually decide:

```
job
 |
 +-- type
 +-- latency target
 +-- resource requirement
 +-- cost budget
 +-- privacy requirement
 |
 v
worker selection
```

This creates a natural path into AI infrastructure without inventing infrastructure merely for its own sake.

---

# 44. Deployment Progression

## Development

```
Docker Compose
```

## Initial Production

A simple managed deployment is sufficient.

Possible architecture:

```
Vercel / equivalent -> frontend
cloud container      -> API
managed PostgreSQL
managed Redis
S3-compatible storage
worker containers
```

## Later

Only when justified:

```
Kubernetes
GPU nodes
autoscaling
multi-region
```

Do not use Kubernetes simply because it looks impressive.

---

# 45. CI/CD

GitHub Actions should eventually run:

```
lint
unit tests
integration tests
accessibility tests
frontend build
backend build
container build
security checks
```

On merge:

```
build
   |
   v
staging
   |
   v
smoke tests
   |
   v
production
```

---

# 46. Documentation

Maintain:

```
README.md
ARCHITECTURE.md
ACCESSIBILITY.md
PRIVACY.md
EVALUATION.md
CONTRIBUTING.md
```

And Architecture Decision Records:

```
docs/adr/

001-semantic-ir.md
002-job-queue.md
003-object-storage.md
004-model-gateway.md
```

For each major decision record:

```
Context
Decision
Alternatives
Consequences
```

---

# 47. Open-Source Strategy

A meaningful open-source release should include more than application code.

Publish:

```
AccessLayer application
semantic IR specification
benchmark framework
sample evaluation corpus where licensing permits
evaluation scripts
accessibility testing guide
architecture documentation
```

Potentially the most reusable contribution could become the **IR and benchmark**, not the web application itself.

---

# 48. Ethics

AccessLayer serves people, not accessibility metrics.

Principles:

1. Do not infer disability diagnoses.
2. Do not claim AI output is automatically accessible.
3. Preserve the original source.
4. Expose uncertainty.
5. Let users control transformations.
6. Do not silently alter factual or mathematical content.
7. Evaluate with people who use assistive technology.
8. Protect uploaded documents.
9. Make generated descriptions correct before making them impressive.
10. Treat accessibility experts as collaborators, not validation at the end.

---

# 49. Semester Definition of Done

AccessLayer v0.1 is finished when a user can:

1. Open the deployed web application.
2. Upload a supported academic PDF.
3. Receive asynchronous processing status.
4. Open the transformed document.
5. Navigate meaningful headings with a keyboard/screen reader.
6. Read paragraphs in a sensible order.
7. Navigate supported tables semantically.
8. Access useful descriptions for supported figures.
9. Access exact and appropriately represented equations where supported.
10. Jump from transformed content to the original source location.
11. Provide feedback on problematic transformations.
12. Delete their document.

And the engineering team can:

1. Reproduce benchmark results.
2. Identify which model/version produced an output.
3. Observe job failures and latency.
4. Retry failed jobs safely.
5. Deploy the system reproducibly.

Anything beyond this is optional for v0.1.

---

# 50. First 14 Days

## Day 1

Read about:

```
semantic HTML
screen readers
PDF accessibility
reading order
accessible tables
```

Use VoiceOver to navigate several websites and PDFs yourself.

Do not code yet.

---

## Day 2

Collect 10 academic PDFs with different structures.

Create:

```
benchmark/docs/
```

Document what breaks in each one.

---

## Day 3

Contact relevant Cornell accessibility/assistive-technology stakeholders.

Prepare a one-page project description.

Do not pitch a finished solution.

Ask for problem-discovery conversations.

---

## Day 4

Create repository.

Initialize:

```
Next.js frontend
FastAPI backend
PostgreSQL
Docker Compose
```

Add CI.

---

## Day 5

Implement:

```
POST /documents
GET /documents/{id}
```

Store document metadata.

---

## Day 6

Add object storage.

Upload and retrieve PDFs securely.

---

## Day 7

Build first PDF extraction experiment.

Compare at least two extraction libraries on your benchmark documents.

Record results.

---

## Day 8

Define Semantic IR v0.

Write:

```
docs/architecture/semantic-ir.md
```

---

## Day 9

Implement:

```
PDF -> paragraphs/headings -> IR
```

Ignore figures/tables/equations temporarily.

---

## Day 10

Build the first semantic HTML reader.

Keyboard-test everything.

---

## Day 11

Test with VoiceOver.

Write down every frustrating interaction.

Fix the worst five.

---

## Day 12

Implement asynchronous processing.

```
upload
 -> queue
 -> worker
 -> IR
```

---

## Day 13

Build processing-status UI and failure handling.

Do not fake success states.

---

## Day 14

Demo:

```
Upload real paper
      |
      v
Process asynchronously
      |
      v
Generate semantic IR
      |
      v
Navigate accessible web representation
```

Write a short retrospective:

```
What worked?
What failed?
What did users/experts tell me?
What assumptions were wrong?
What should Week 3 prioritize?
```

---

# 51. Longer-Term Vision

If the PDF experiment works, AccessLayer could evolve from an application into an **accessibility infrastructure layer**.

```
                    DIGITAL CONTENT

        PDFs      Slides      Web      Images
          \          |         |          /
           \         |         |         /
            +--------+---------+--------+
                         |
                         v
                    ACCESSLAYER
                         |
                 Semantic Content IR
                         |
       +-----------------+-----------------+
       |                 |                 |
       v                 v                 v
 Assistive reader   Author tooling       API
       |                 |                 |
       v                 v                 v
   Students          Educators         Platforms
```

The long-term objective is not:

> “Use AI to make PDFs nicer.”
> 

It is:

> **Create an intelligent semantic accessibility layer between digital content and the interfaces people use to access it.**
> 

But the path to that vision begins with one measurable problem:

> **Make academic PDFs meaningfully easier to navigate and understand with assistive technology, and prove that improvement through rigorous evaluation.**
>