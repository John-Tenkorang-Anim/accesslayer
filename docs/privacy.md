# Privacy and security

Uploaded documents can be private: unpublished work, course materials,
personal notes. Privacy is part of the architecture, not a later feature
(README section 23).

## What happens to a document

| Data | Where | Kept until |
|---|---|---|
| Original PDF | `.data/objects/documents/<id>/original.pdf` | The document is deleted |
| Original e-book or text file (if not a PDF) | `.data/objects/documents/<id>/source.<ext>` | The document is deleted |
| Figure images cut from the PDF | `.data/objects/documents/<id>/figures/` | The document is deleted |
| Highlights and notes | database (`annotations`) | The document is deleted |
| Workspace and reading level | the reader's browser (`localStorage`) | Cleared in the browser |
| Semantic IR | `.data/objects/documents/<id>/semantic.json` | The document is deleted |
| Metadata, job history | database (`documents`, `jobs`) | The document is deleted |
| AI predictions (inputs hash + outputs) | database (`predictions`) | The document is deleted |
| Feedback | database (`feedback`) | The document is deleted |

**Delete means delete.** `DELETE /documents/{id}` (the Delete button) removes
the PDF, the IR, figure images, jobs, predictions, feedback, highlights and
notes. Nothing is soft-deleted.

## AI and third parties

- AI is **off** unless the operator sets `ACCESSLAYER_MODEL_PROVIDER`.
- Even then, nothing is sent unless the **uploader ticks the box**. The box
  says what is sent and to whom.
- What is sent depends on the feature:
  - *Figure and equation descriptions* (uploader ticks the box): images of
    individual figures and equations, their captions, text printed inside
    them, and the sentences that cite them. **Not** the whole PDF.
  - *Explain* (reader presses it): the chosen passage and the text of the
    section around it.
  - *Ask* (reader sends a question): the question, earlier turns of the
    conversation, and the document's text (up to about 120,000 characters).
    If "Search the web" is on, Claude may run web searches; the sources it
    used are shown under the answer. Operators can turn web search off with
    `ACCESSLAYER_AI_WEB_SEARCH=false`.
- Explanations and answers are recorded in `predictions` like other AI output.
- Uploaded documents are never used to train models by AccessLayer.

## Security measures in v0.1

- Upload size limit (`ACCESSLAYER_MAX_UPLOAD_MB`, enforced while streaming)
  and page limit (`ACCESSLAYER_MAX_PAGES`).
- File type checked by content (PDF header, EPUB/XPS zip contents, MOBI and
  FB2 signatures, UTF-8 for text), not only by name.
- Figure images are served with `Content-Security-Policy: default-src 'none'`
  and `X-Content-Type-Options: nosniff`, so an SVG cannot run scripts.
- Password-protected and corrupt PDFs are rejected with a clear message.
- Document ids are validated against a strict pattern; storage keys cannot
  escape the storage root.
- Page renders are capped at 4 million pixels.
- CORS allows only the configured web origins.
- `.data/` and `.env` are git-ignored.

## Not yet done (required before any shared deployment)

- [ ] Authentication and per-user document ownership. **v0.1 has no auth: run it only locally.**
- [ ] TLS (terminate at a reverse proxy).
- [ ] Encryption at rest and signed, expiring file URLs (with S3-compatible storage).
- [ ] Sandbox PDF parsing (separate, unprivileged worker container).
- [ ] Rate limiting.
- [ ] An automatic retention period (for example, delete after 30 days).
- [ ] A written retention and deletion policy shown in the app.
