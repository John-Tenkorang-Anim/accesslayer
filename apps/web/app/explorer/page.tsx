import { ScanSearch } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

import { AppShell } from "@/components/AppShell";
import { blockLabel, captionBody } from "@/features/reader/labels";
import { unstable_rethrow } from "next/navigation";

import { ApiError, type DocumentSummary, figureUrl } from "@/lib/api";
import type { FigureNode, SemanticDocument } from "@/lib/ir";
import { server } from "@/lib/serverApi";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Visual explorer" };

const MAX_DOCUMENTS = 12;

/**
 * Every figure from your documents, to open in the Visual Explorer.
 */
export default async function ExplorerIndex() {
  let documents: DocumentSummary[] = [];
  let apiError = "";
  try {
    documents = (await server.documents()).filter((d) => d.status === "READY").slice(0, MAX_DOCUMENTS);
  } catch (err) {
    unstable_rethrow(err);
    apiError = err instanceof ApiError ? err.message : "The AccessLayer server is unavailable.";
  }
  const irs = (
    await Promise.all(documents.map((d) => server.semantic(d.id).catch(() => null)))
  ).filter((ir): ir is SemanticDocument => ir !== null);
  const groups = irs
    .map((ir) => ({
      ir,
      figures: ir.nodes.filter((n): n is FigureNode => n.type === "figure" && n.region_detected),
    }))
    .filter((g) => g.figures.length > 0);

  return (
    <AppShell current="explorer">
      <main id="main" className="page-main" tabIndex={-1}>
        <header className="page-header">
          <p className="eyebrow">Visual explorer</p>
          <h1>Figures</h1>
          <p className="lead-small">
            Open any figure to see it large, with its caption, the words printed in it, where the
            text mentions it, and where on the page it came from.
          </p>
          <p className="hint">
            Uploading a picture on its own (PNG or JPEG) is not available yet; figures come from
            your documents.
          </p>
        </header>

        {apiError && (
          <div className="message message-error" role="alert">
            <p>{apiError}</p>
          </div>
        )}

        {!apiError && groups.length === 0 && (
          <div className="card empty-state">
            <p className="empty-title">No figures yet</p>
            <p>
              Figures appear here once a document with figures is ready.{" "}
              <Link href="/workspace#upload">Upload a document</Link>.
            </p>
          </div>
        )}

        {groups.map(({ ir, figures }) => (
          <section key={ir.document_id} className="explorer-group" aria-labelledby={`g-${ir.document_id}`}>
            <h2 id={`g-${ir.document_id}`}>{ir.title}</h2>
            <ul className="figure-grid" role="list">
              {figures.map((f) => {
                const label = blockLabel(f);
                const caption = captionBody(f.caption);
                return (
                  <li key={f.id}>
                    <Link href={`/documents/${ir.document_id}/figures/${f.id}`} className="figure-tile">
                      <span className="figure-tile-image">
                        <img src={figureUrl(ir.document_id, f.id)} alt="" loading="lazy" />
                      </span>
                      <span className="figure-tile-text">
                        <span className="figure-label">{label}</span>
                        {caption && <span className="figure-tile-caption">{caption}</span>}
                      </span>
                      <ScanSearch size={16} aria-hidden="true" className="figure-tile-icon" />
                    </Link>
                  </li>
                );
              })}
            </ul>
          </section>
        ))}
      </main>
    </AppShell>
  );
}
