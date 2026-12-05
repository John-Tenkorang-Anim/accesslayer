# Privacy and security

Uploaded documents can be private: unpublished work, course materials,
personal notes. Privacy is part of the architecture, not a later feature
(README section 23).

## What happens to a document

| Data | Where | Kept until |
|---|---|---|
| Original PDF | `.data/objects/documents/<id>/original.pdf` | The document is deleted |
| Semantic IR | `.data/objects/documents/<id>/semantic.json` | The document is deleted |
| Metadata, job history | database (`documents`, `jobs`) | The document is deleted |
| AI predictions (inputs hash + outputs) | database (`predictions`) | The document is deleted |
| Feedback | database (`feedback`) | The document is deleted |

**Delete means delete.** `DELETE /documents/{id}` (the Delete button) removes
the PDF, the IR, jobs, predictions and feedback. Nothing is soft-deleted.

## AI and third parties

- AI is **off** unless the operator sets `ACCESSLAYER_MODEL_PROVIDER`.
- Even then, nothing is sent unless the **uploader ticks the box**. The box
  says what is sent and to whom.
- What is sent: images of individual figures and equations, their captions,
  text printed inside them, and the sentences that cite them. **Not** the
  whole PDF.
- Uploaded documents are never used to train models by AccessLayer.

## Security measures in v0.1

- Upload size limit (`ACCESSLAYER_MAX_UPLOAD_MB`, enforced while streaming)
  and page limit (`ACCESSLAYER_MAX_PAGES`).
- File type checked by content (`%PDF-` header), not only by name.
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
