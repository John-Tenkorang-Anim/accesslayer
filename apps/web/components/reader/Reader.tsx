/**
 * The reader: a document rebuilt as a calm, readable web page, with study
 * tools on top.
 *
 * The text itself is server-rendered semantic HTML (h1-h6, p, figure, table,
 * MathML), so it is readable with JavaScript off and navigable with every
 * screen reader's heading, landmark, list and table commands. Highlights,
 * notes, explanations, questions and the workspace are layered on by client
 * components that share one StudyProvider.
 *
 *   [Contents]  |  [the document]  |  [study panel: Explain · Ask · Notes · Workspace]
 *                     [dock: opens the study panel]
 */

import { DeleteButton } from "@/components/DeleteButton";
import { type Annotation, type DocumentDetail, type ServerConfig, originalPdfUrl } from "@/lib/api";
import type { SemanticDocument } from "@/lib/ir";

import { ExplainButton } from "./BlockActions";
import { NodeView } from "./NodeView";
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
  const warnings = ir.issues.filter((i) => i.severity !== "info");
  const words = ir.nodes.reduce(
    (n, node) => n + ("text" in node && node.type !== "equation" ? node.text.split(/\s+/).length : 0),
    0,
  );
  const minutes = Math.max(1, Math.round(words / 230));

  return (
    <StudyProvider
      documentId={ir.document_id}
      initialAnnotations={annotations}
      aiAvailable={config?.ai_available ?? false}
      aiProvider={config?.ai_provider ?? null}
      webSearchAvailable={config?.web_search ?? false}
    >
      <div className="reader">
        <TableOfContents ir={ir} />

        <main id="main" className="document" tabIndex={-1}>
          <article lang={ir.language} aria-labelledby="document-title">
            <header className="document-header">
              <p className="eyebrow">
                {ir.page_count} {ir.page_count === 1 ? "page" : "pages"} · about {minutes} min read
              </p>
              <h1 id="document-title">{ir.title}</h1>
              <div className="header-actions">
                <ExplainButton nodeId="" label="Summarize it for me" />
                <a className="text-button" href={originalPdfUrl(ir.document_id)}>
                  Open the original
                </a>
              </div>

              <details className="about">
                <summary>
                  How this was made
                  {warnings.length > 0 &&
                    ` · ${warnings.length} ${warnings.length === 1 ? "thing" : "things"} to check`}
                </summary>
                <p>
                  AccessLayer rebuilt this from the layout of “{detail.filename}”. Headings, reading
                  order, figures and tables are recovered automatically and can contain mistakes;
                  each one links to its page in the original.
                </p>
                {ir.issues.length > 0 && (
                  <ul>
                    {ir.issues.map((issue, i) => (
                      <li key={i}>
                        {issue.message}{" "}
                        {issue.node_id && <a href={`#${issue.node_id}`}>Go there</a>}
                      </li>
                    ))}
                  </ul>
                )}
                <p className="hint">
                  Pipeline {ir.pipeline_version}, format {ir.schema_version}.
                </p>
              </details>
            </header>

            {ir.nodes.map((node) => (
              <NodeView key={node.id} node={node} documentId={ir.document_id} />
            ))}
          </article>

          <footer className="reader-end">
            <p>Done with this document? Deleting removes the file, this version and your notes.</p>
            <DeleteButton documentId={ir.document_id} name={ir.title} redirectTo="/" />
          </footer>
        </main>

        <StudyPanel />
      </div>
      <SelectionToolbar />
      <StudyDock />
    </StudyProvider>
  );
}
