/**
 * The accessible reader: renders a Semantic IR document as plain, semantic HTML.
 *
 * This is a server component. The document is real HTML (h1-h6, p, figure,
 * table, MathML) delivered with the page, so it is readable with JavaScript
 * off, fast on slow devices, and navigable with every screen reader's heading,
 * landmark, list and table commands.
 *
 * Layout:  [skip link] [site header]
 *          <nav Contents>  |  <main> <article> header, about, nodes </article> </main>
 */

import { DeleteButton } from "@/components/DeleteButton";
import { type DocumentDetail, originalPdfUrl } from "@/lib/api";
import type { SemanticDocument } from "@/lib/ir";

import { NodeView } from "./NodeView";
import { TableOfContents } from "./TableOfContents";

export function Reader({ detail, ir }: { detail: DocumentDetail; ir: SemanticDocument }) {
  const aiModels = new Set<string>();
  for (const node of ir.nodes) {
    if (node.type === "figure" && node.description) aiModels.add(node.description.model);
    if (node.type === "equation" && node.explanation) aiModels.add(node.explanation.model);
  }
  const warnings = ir.issues.filter((i) => i.severity !== "info");

  return (
    <div className="reader">
      <TableOfContents ir={ir} />

      <main id="main" className="document" tabIndex={-1}>
        <article lang={ir.language} aria-labelledby="document-title">
          <header className="document-header">
            <p className="eyebrow">Accessible version of {detail.filename}</p>
            <h1 id="document-title">{ir.title}</h1>
            <p className="document-meta">
              {ir.page_count} {ir.page_count === 1 ? "page" : "pages"} in the original ·{" "}
              <a href={originalPdfUrl(ir.document_id)}>Open the original PDF</a>
            </p>

            {aiModels.size > 0 && (
              <p className="message">
                Some figure and equation descriptions were written by AI ({[...aiModels].join(", ")}
                ). They are labeled “Written by AI” and can contain mistakes; each one links to
                the original.
              </p>
            )}

            <details className="about">
              <summary>
                About this conversion
                {warnings.length > 0 &&
                  ` (${warnings.length} ${warnings.length === 1 ? "thing" : "things"} to know)`}
              </summary>
              <p>
                AccessLayer rebuilt this document from the layout of the PDF. Headings, reading
                order, tables and equations are reconstructed automatically and may contain
                errors. Use the “View original” controls to compare.
              </p>
              {ir.issues.length > 0 && (
                <ul>
                  {ir.issues.map((issue, i) => (
                    <li key={i}>
                      {issue.severity === "warning" && <strong>Note: </strong>}
                      {issue.message}{" "}
                      {issue.node_id && <a href={`#${issue.node_id}`}>Go there</a>}
                    </li>
                  ))}
                </ul>
              )}
              <p className="hint">
                Pipeline {ir.pipeline_version}, document format {ir.schema_version}.
              </p>
            </details>
          </header>

          {ir.nodes.map((node) => (
            <NodeView key={node.id} node={node} documentId={ir.document_id} />
          ))}
        </article>

        <div className="reader-actions message">
          <p>
            Done with this document? Deleting removes the PDF, this version and any feedback.
          </p>
          <DeleteButton documentId={ir.document_id} name={ir.title} redirectTo="/" />
        </div>
      </main>
    </div>
  );
}
