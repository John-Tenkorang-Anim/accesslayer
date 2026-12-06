import Link from "next/link";

import { DeleteButton } from "@/components/DeleteButton";
import { UploadForm } from "@/features/upload/UploadForm";
import {
  ApiError,
  type DocumentSummary,
  STATUS_TEXT,
  type ServerConfig,
  server,
} from "@/lib/api";

export const dynamic = "force-dynamic";

export default async function HomePage() {
  let config: ServerConfig | null = null;
  let documents: DocumentSummary[] = [];
  let apiError = "";
  try {
    [config, documents] = await Promise.all([server.config(), server.documents()]);
  } catch (err) {
    apiError = err instanceof ApiError ? err.message : "The AccessLayer server is unavailable.";
  }

  return (
    <main id="main" className="page" tabIndex={-1}>
      <section className="hero" aria-labelledby="page-title">
        <h1 id="page-title">Read anything, your way.</h1>
        <p className="lead">
          Papers, books, stories, reports. AccessLayer turns a PDF, e-book or text file into a
          calm page you can read in the right order, highlight, take notes on, calculate with,
          and ask questions about, explained as simply as you need.
        </p>
      </section>

      {apiError ? (
        <div className="message message-error" role="alert">
          <p className="message-title">AccessLayer can’t reach its server.</p>
          <p>{apiError}</p>
        </div>
      ) : (
        <UploadForm config={config} />
      )}

      <section aria-labelledby="documents-heading" id="documents">
        <h2 id="documents-heading" tabIndex={-1}>
          Your documents
        </h2>
        {documents.length === 0 ? (
          <p className="hint">Nothing here yet. Your documents will appear here.</p>
        ) : (
          <ul className="document-list" role="list">
            {documents.map((doc) => {
              const name = doc.title || doc.filename;
              return (
                <li key={doc.id}>
                  <div>
                    <Link href={`/documents/${doc.id}`} className="doc-title">
                      {name}
                    </Link>
                    <span className="doc-meta">
                      <span className="status-pill">{STATUS_TEXT[doc.status]}</span>{" "}
                      {doc.page_count ? `${doc.page_count} pages · ` : ""}
                      Added {formatDate(doc.created_at)}
                    </span>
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
  );
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleString("en-US", { dateStyle: "medium", timeStyle: "short" });
}
