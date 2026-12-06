# Contributing to AccessLayer

Thank you for helping make academic documents usable by everyone.

## Ground rules

1. **Accessibility is a requirement, not a feature.** A change that makes the app
   harder to use with a keyboard or screen reader is a bug, however nice it looks.
2. **Never silently change meaning.** Exact content (captions, table cells,
   equation text) is never rewritten. AI output goes in `GeneratedText` and is
   labeled in the UI.
3. **Show uncertainty.** If the pipeline isn't sure, the IR says so (`confidence`,
   `issues`) and the reader shows it.
4. **Measure, don't claim.** Benchmark numbers come from `make bench`, not from memory.

## Setup

```bash
make setup    # Python venv + npm packages + Playwright's Chromium
make dev      # API on :8000 (with a worker), web on :3000
```

Requirements: Python 3.11+, Node 20+. Optional: Tesseract (for scanned pages),
and Anthropic credentials (for AI descriptions; see `.env.example`).

## Where things live

Start with [docs/architecture/README.md](docs/architecture/README.md). In short:

| I want to… | Look at |
|---|---|
| Improve heading, list, caption or equation detection | `services/api/accesslayer/pipeline/classify.py` |
| Fix reading order | `services/api/accesslayer/pipeline/reading_order.py` (+ `tests/test_reading_order.py`) |
| Change how paragraphs, references or heading levels are assembled | `services/api/accesslayer/pipeline/build.py` |
| Add a field or node type to the IR | `ir/schema.py`, `apps/web/lib/ir.ts`, `docs/architecture/semantic-ir.md` (all three) |
| Change an AI prompt | `services/api/accesslayer/ai/prompts.py`, and **bump its version** |
| Change how something looks or reads | `apps/web/features/reader/` and `apps/web/app/globals.css` |
| Add a reading setting | `apps/web/lib/preferences.ts` + a CSS rule on the `data-*` attribute |

## Before you open a pull request

```bash
make lint      # ruff + TypeScript
make test      # pytest + Playwright/axe
make bench     # if you touched the pipeline: did scores go down?
```

For reader changes, also do the relevant parts of the manual checklist in
[docs/accessibility/README.md](docs/accessibility/README.md) (at least keyboard-only and one screen reader).

## Style

- Python: ruff (lint + format), type hints, docstrings that explain *why*.
- TypeScript: strict mode; semantic HTML before ARIA; no new UI library without a
  reason written in the PR.
- Write user-facing text as one plain sentence that says what happened and what to
  do next. Avoid jargon ("IR", "OCR") in the reader unless it is explained.
- Record significant decisions as an ADR in `docs/adr/` (Context, Decision,
  Alternatives, Consequences).

## Research ethics

Don't ask people to disclose diagnoses. When testing with users, focus on tasks,
tools and barriers, and get the appropriate approval first. Never commit
real student documents or anything you don't have the rights to share.
