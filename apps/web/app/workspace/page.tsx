import { BookOpen, FileText } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { unstable_rethrow } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { DeleteButton } from "@/components/DeleteButton";
import { UploadForm } from "@/features/upload/UploadForm";
import { ContinueReading, ProgressNote } from "@/features/workspace/ContinueReading";
import { ExampleButton } from "@/features/workspace/ExampleButton";
import {
  ApiError,
  type DocumentSummary,
  type JobState,
  STATUS_TEXT,
  type ServerConfig,
} from "@/lib/api";
import { server } from "@/lib/serverApi";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Workspace" };

const STATUS_BADGE: Record<JobState, string> = {
  QUEUED: "badge",
  PARSING: "badge badge-accent",
  OCR: "badge badge-accent",
  LAYOUT: "badge badge-accent",
  SEMANTIC_PROCESSING: "badge badge-accent",
  VALIDATING: "badge badge-accent",
  READY: "badge badge-ok",
  FAILED: "badge badge-error",
};

export default async function WorkspacePage() {
  let config: ServerConfig | null = null;
  let documents: DocumentSummary[] = [];
  let apiError = "";
  try {
    [config, documents] = await Promise.all([server.config(), server.documents()]);
  } catch (err) {
    unstable_rethrow(err);
    apiError = err instanceof ApiError ? err.message : "The AccessLayer server is unavailable.";
  }
  const ready = documents.filter((d) => d.status === "READY").map((d) => d.id);

  return (
    <AppShell current="workspace">
      <main id="main" className="page-main" tabIndex={-1}>
        <header className="page-header">
          <p className="eyebrow">Workspace</p>
          <h1>Overview</h1>
          <p className="lead-small">
            Upload a document to read it with headings in order, real tables, readable
            equations and figures you can explore.
          </p>
        </header>

        {apiError && (
          <div className="message message-error" role="alert">
            <p className="message-title">AccessLayer can’t reach its server.</p>
            <p>{apiError}</p>
          </div>
        )}

        <ContinueReading available={ready} />

        <div className="workspace-grid">
          <section id="upload" className="card upload-card" aria-labelledby="upload-heading">
            <h2 id="upload-heading">Upload a document</h2>
            {apiError ? (
              <p className="hint">Uploading is unavailable until the server can be reached.</p>
            ) : (
              <UploadForm config={config} />
            )}
          </section>

          <section id="examples" className="card example-card" aria-labelledby="examples-heading">
            <h2 id="examples-heading">Example document</h2>
            <p>
              A short, generated two-column paper with headings, a table, a figure, an equation
              and references. It is a sample, not a real publication.
            </p>
            {!apiError && <ExampleButton label="Open the example" className="button button-outline" />}
          </section>
        </div>

        <section id="documents" aria-labelledby="documents-heading" className="documents">
          <div className="row-between">
            <h2 id="documents-heading" tabIndex={-1}>
              My documents
            </h2>
            {documents.length > 0 && (
              <span className="hint">
                {documents.length} {documents.length === 1 ? "document" : "documents"}
              </span>
            )}
          </div>
          {documents.length === 0 ? (
            <div className="card empty-state">
              <p className="empty-title">Nothing here yet.</p>
              <p>Your documents will appear here after you upload one.</p>
            </div>
          ) : (
            <ul className="doc-grid" role="list">
              {documents.map((doc) => {
                const name = doc.title || doc.filename;
                const kind = doc.filename.split(".").pop()?.toUpperCase() ?? "PDF";
                const sample = doc.filename.includes("(generated example)");
                return (
                  <li key={doc.id} className="doc-card">
                    <span className="doc-icon" aria-hidden="true">
                      {sample ? <BookOpen size={20} /> : <FileText size={20} />}
                    </span>
                    <div className="doc-body">
                      <Link href={`/documents/${doc.id}`} className="doc-title">
                        {name}
                      </Link>
                      <p className="doc-meta">
                        <span className={STATUS_BADGE[doc.status]}>{STATUS_TEXT[doc.status]}</span>
                        <span className="badge">{kind}</span>
                        {sample && <span className="badge">Sample</span>}
                        <span>
                          {doc.page_count ? `${doc.page_count} pages · ` : ""}Added {formatDate(doc.created_at)}
                        </span>
                      </p>
                      {doc.status === "READY" && <ProgressNote documentId={doc.id} />}
                    </div>
                    <DeleteButton documentId={doc.id} name={name} focusAfterId="documents-heading" />
                  </li>
                );
              })}
            </ul>
          )}
        </section>
        <p id="announcer" role="status" className="visually-hidden" />
      </main>
    </AppShell>
  );
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleString("en-US", { dateStyle: "medium", timeStyle: "short" });
}
