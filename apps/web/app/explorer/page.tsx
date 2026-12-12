import type { Metadata } from "next";
import Link from "next/link";

import { AppShell } from "@/components/AppShell";
import { blockLabel, captionBody } from "@/features/reader/labels";
import { unstable_rethrow } from "next/navigation";

import { type FigureGroup, FigureSearch } from "@/features/visual-explorer/FigureSearch";
import { ApiError, type DocumentSummary } from "@/lib/api";
import type { FigureNode, SemanticDocument } from "@/lib/ir";
import { server } from "@/lib/serverApi";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Visual explorer" };

const MAX_DOCUMENTS = 12;

/**
 * Every figure from your documents, searchable, to open in the Visual Explorer.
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

  const config = await server.config().catch(() => null);
  const figureGroups: FigureGroup[] = groups.map(({ ir, figures }) => ({
    documentId: ir.document_id,
    title: ir.title,
    figures: figures.map((f) => {
      const caption = captionBody(f.caption);
      return {
        id: f.id,
        label: blockLabel(f),
        caption,
        text: [blockLabel(f), caption, f.title, f.labels.join(" "), f.description?.text]
          .filter(Boolean)
          .join(" ")
          .toLowerCase(),
      };
    }),
  }));

  return (
    <AppShell current="explorer">
      <main id="main" className="page-main" tabIndex={-1}>
        <header className="page-header">
          <h1>Figures</h1>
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
              Figures from your documents appear here. <Link href="/workspace#upload">Upload a document</Link>.
            </p>
          </div>
        )}

        {groups.length > 0 && <FigureSearch groups={figureGroups} aiAvailable={config?.ai_available ?? false} />}
      </main>
    </AppShell>
  );
}
