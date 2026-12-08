# Privacy and security

Uploaded documents can be private: unpublished work, course materials,
personal notes. Privacy is part of the architecture, not a later feature
([project plan](project-plan.md), section 23).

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
| Account: email, password hash | database (`users`) | Removed by the operator |
| Sign-ins: a hash of each sign-in token | database (`auth_sessions`) | Sign-out, or the next sign-in after it expires (30 days) |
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

## Accounts

Every document belongs to the account that uploaded it. Another account gets
"not found" for it (the same answer as for a document that does not exist),
and the list of documents shows only your own. Highlights, notes, feedback and
AI help go through the document, so they are private in the same way.

- Passwords are stored as scrypt hashes, never as text.
- Signing in sets one cookie: `HttpOnly` (no script can read it),
  `SameSite=Lax`, and `Secure` whenever the site is served over HTTPS. The
  database keeps only a SHA-256 hash of its value, so a copy of the database
  cannot be used to sign in.
- Five wrong passwords for one email in 15 minutes pause sign-in for that
  email for 5 minutes. A wrong password and an unknown email get the same
  answer.
- Documents uploaded before accounts existed belong to the first account
  created.
- An operator can turn sign-up off (`ACCESSLAYER_ALLOW_SIGNUP=false`) and
  create accounts with `accesslayer-user create EMAIL`;
  `accesslayer-user password EMAIL` sets a new password and signs the
  account out everywhere.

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

- [x] Accounts and per-user document ownership (see above).
- [ ] Deleting an account (and its documents) from the app; email verification and password reset by email.
- [ ] TLS (terminate at a reverse proxy).
- [ ] Encryption at rest and signed, expiring file URLs (with S3-compatible storage).
- [ ] Sandbox PDF parsing (separate, unprivileged worker container).
- [ ] Rate limiting beyond sign-in (uploads, AI requests).
- [ ] An automatic retention period (for example, delete after 30 days).
- [ ] A written retention and deletion policy shown in the app.
