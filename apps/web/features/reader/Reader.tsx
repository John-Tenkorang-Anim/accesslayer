/**
 * The reader: a document rebuilt as a calm, readable page, in three panels.
 *
 *   ┌──────────────┬───────────────────────────────┬────────────────────┐
 *   │ sidebar      │ top bar: search · view · read aloud · export · aA   │
 *   │  brand, nav  ├───────────────────────────────┬────────────────────┤
 *   │  Contents:   │ reading canvas                │ Insights · Notes · │
 *   │  sections,   │  (or the original PDF, or     │ Chat · Workspace   │
 *   │  figures,    │   both side by side)          │                    │
 *   │  tables, eqs │                               │                    │
 *   └──────────────┴───────────────────────────────┴────────────────────┘
 *
 * The text itself is server-rendered semantic HTML (h1-h6, p, figure, table,
 * MathML), so it is readable with JavaScript off and navigable with every
 * screen reader's heading, landmark, list and table commands. Highlights,
 * notes, insights, chat and the workspace are layered on by client
 * components that share one StudyProvider. Either side panel can be hidden.
 */

import { FileText } from "lucide-react";
import Link from "next/link";

import { AppShell } from "@/components/AppShell";
import { DeleteButton } from "@/components/DeleteButton";
import { type Annotation, type DocumentDetail, type ServerConfig, originalPdfUrl } from "@/lib/api";
import { citingPassages, indexReferences, parseReferences } from "@/lib/citations";
import type { IRNode, SemanticDocument } from "@/lib/ir";
import { findMentions } from "@/lib/mentions";

import { ExplainButton } from "./BlockActions";
import { CodeListings } from "./code/CodeBlock";
import { ShowContentsButton } from "./ContentsToggle";
import { NodeView } from "./NodeView";
import {
  DocumentSearch,
  ExportMenu,
  OriginalView,
  PanelToggle,
  ReadAloudButton,
  ReaderFrame,
  ViewSwitch,
} from "./ReaderToolbar";
import { ReaderPopovers } from "./Popovers";
import { ReadingProgress } from "./ReadingProgress";
import { SelectionToolbar } from "./SelectionToolbar";
import { StudyProvider } from "./StudyContext";
import { StudyDock, StudyPanel } from "./StudyPanel";
import { TableOfContents } from "./TableOfContents";

export function Reader({
  detail,
  ir,
  config,
  annotations,
}: {
  detail: DocumentDetail;
  ir: SemanticDocument;
  config: ServerConfig | null;
  annotations: Annotation[];
}) {
  const words = ir.nodes.reduce(
    (n, node) =>
      n +
      ("text" in node && node.type !== "equation" && node.type !== "code"
        ? node.text.split(/\s+/).length
        : 0),
    0,
  );
  const minutes = Math.max(1, Math.round(words / 230));
  const blocks: Record<string, IRNode> = Object.fromEntries(
    ir.nodes
      .filter((n) => n.type === "figure" || n.type === "table" || n.type === "equation")
      .map((n) => [n.id, n]),
  );
  const kind = detail.filename.split(".").pop()?.toUpperCase() ?? "PDF";
  const references = parseReferences(ir);
  const citedIn = citingPassages(ir, indexReferences(references));
  // Sections, and the section each passage is in, for grouping notes.
  const sections: { id: string; title: string }[] = [];
  const sectionOf: Record<string, string> = {};
  for (const node of ir.nodes) {
    if (node.type === "heading") {
      sections.push({ id: node.id, title: [node.number, node.text].filter(Boolean).join(" ") });
    } else if (sections.length > 0) {
      sectionOf[node.id] = sections[sections.length - 1].id;
    }
  }

  return (
    <StudyProvider
      documentId={ir.document_id}
      initialAnnotations={annotations}
      aiAvailable={config?.ai_available ?? false}
      aiProvider={config?.ai_provider ?? null}
      webSearchAvailable={config?.web_search ?? false}
      blocks={blocks}
      mentions={findMentions(ir)}
      references={references}
      citedIn={citedIn}
      sections={sections}
      sectionOf={sectionOf}
    >
      <AppShell
        current="documents"
        layout="reader"
        sidebar={<TableOfContents ir={ir} />}
        topbarStart={
          <>
            <ShowContentsButton />
            <DocumentSearch />
          </>
        }
        topbarEnd={
          <>
            <ViewSwitch />
            <ReadAloudButton />
            <ExportMenu documentId={ir.document_id} title={ir.title} />
            <PanelToggle />
          </>
        }
      >
        <ReaderFrame>
          <main id="main" className="canvas" tabIndex={-1}>
            <ReadingProgress documentId={ir.document_id} title={ir.title} />
            <div className="document">
              <nav aria-label="Breadcrumb" className="breadcrumb">
                <ol role="list">
                  <li>
                    <Link href="/workspace#documents">My documents</Link>
                  </li>
                  <li>
                    <span aria-current="page">{ir.title}</span>
                  </li>
                </ol>
              </nav>

              <article lang={ir.language} aria-labelledby="document-title">
                <header className="document-header">
                  <p className="document-meta">
                    <span className="badge">
                      <FileText size={12} aria-hidden="true" />
                      {kind}
                    </span>
                    <span>
                      {ir.page_count} {ir.page_count === 1 ? "page" : "pages"} · about {minutes} min
                      read
                    </span>
                  </p>
                  <h1 id="document-title">{ir.title}</h1>
                  <div className="header-actions">
                    <ExplainButton nodeId="" label="Summarize it for me" />
                    <a className="text-button" href={originalPdfUrl(ir.document_id)}>
                      Open the original
                    </a>
                  </div>
                </header>

                <CodeListings
                  listings={ir.nodes.flatMap((n) =>
                    n.type === "code" ? [{ id: n.id, language: n.language, role: n.role, text: n.text }] : [],
                  )}
                >
                  {ir.nodes.map((node) => (
                    <NodeView key={node.id} node={node} documentId={ir.document_id} />
                  ))}
                </CodeListings>
              </article>

              <footer className="reader-end">
                <p>
                  Done with this document? Deleting removes the file, this version and your
                  notes.
                </p>
                <DeleteButton documentId={ir.document_id} name={ir.title} redirectTo="/workspace" />
                <p className="hint">
                  AI-written descriptions are always labeled and can contain mistakes; the original
                  is one click away.
                </p>
              </footer>
            </div>
            <OriginalView documentId={ir.document_id} />
          </main>

          <StudyPanel />
        </ReaderFrame>
      </AppShell>
      <SelectionToolbar />
      <ReaderPopovers />
      <StudyDock />
    </StudyProvider>
  );
}
