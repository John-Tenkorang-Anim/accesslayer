"use client";

/**
 * Insights: what AccessLayer knows about the part of the document you chose.
 *
 * Choose "Describe figure" (or "Details" on an equation or table) and this
 * panel shows, for that block:
 * - what it is and what it says (AI-written text only when it exists, and
 *   always labeled as AI-written),
 * - the words printed inside a figure, the equation in words, a table's shape,
 * - where the text mentions it, and where on which page it came from,
 * - how sure the extraction is.
 *
 * Nothing here is invented: if there is no description, it says so.
 */

import { ArrowUpRight, FileText, Image as ImageIcon, ScanSearch, Sigma, Sparkles, Table2, X } from "lucide-react";
import Link from "next/link";

import { sourcePageHref } from "@/lib/api";
import type { EquationNode, FigureNode, IRNode, TableNode } from "@/lib/ir";

import { CopyButton } from "./CopyButton";
import { blockLabel, captionBody, figureWordsNote } from "./labels";
import { useStudy } from "./StudyContext";

export function BlockInsight() {
  const { selectedId, blocks, select } = useStudy();
  const node = selectedId ? blocks[selectedId] : undefined;
  if (!node) return null;

  return (
    <section className="insight-card" aria-labelledby="insight-title">
      <div className="insight-head">
        <span className="insight-icon" aria-hidden="true">
          <KindIcon node={node} />
        </span>
        <h2 id="insight-title" className="insight-title">
          {node.type === "figure" ? "Figure understanding" : node.type === "equation" ? "Equation details" : "Table details"}
          <span className="insight-subtitle">{blockLabel(node)}</span>
        </h2>
        <button
          type="button"
          className="icon-button"
          aria-label="Stop showing details for this block"
          onClick={() => select(null)}
        >
          <X size={16} aria-hidden="true" />
        </button>
      </div>
      {node.type === "figure" && <FigureInsight node={node} />}
      {node.type === "equation" && <EquationInsight node={node} />}
      {node.type === "table" && <TableInsight node={node} />}
      <Mentions nodeId={node.id} />
      <Provenance node={node} />
    </section>
  );
}

function KindIcon({ node }: { node: IRNode }) {
  if (node.type === "figure") return <ImageIcon size={16} />;
  if (node.type === "equation") return <Sigma size={16} />;
  if (node.type === "table") return <Table2 size={16} />;
  return <FileText size={16} />;
}

function FigureInsight({ node }: { node: FigureNode }) {
  const { documentId, aiAvailable, explain } = useStudy();
  const caption = captionBody(node.caption);
  const description = node.description;

  return (
    <>
      {caption && (
        <p className="insight-caption">
          <span className="field-label">Caption: </span>
          {caption}
        </p>
      )}
      {!caption && node.title && (
        <p className="insight-caption">
          <span className="field-label">Title printed in the figure: </span>
          {node.title}
        </p>
      )}
      {node.labels_from === "not_read" && <p className="hint">{figureWordsNote(node)}</p>}

      {description ? (
        <div className="ai-content">
          <p className="ai-badge">
            <Sparkles size={13} aria-hidden="true" /> Described by AI · may contain mistakes
          </p>
          <p>{description.text}</p>
          {description.detail && (
            <details className="description-detail">
              <summary>Detailed description</summary>
              <p>{description.detail}</p>
            </details>
          )}
          {description.uncertain.length > 0 && (
            <>
              <p className="field-label">The AI was not sure about:</p>
              <ul>
                {description.uncertain.map((u, i) => (
                  <li key={i}>{u}</li>
                ))}
              </ul>
            </>
          )}
          <p className="ai-note">{description.model}</p>
        </div>
      ) : (
        <div className="insight-empty">
          <p>No description has been written for this figure yet.</p>
          {aiAvailable ? (
            <button type="button" className="button button-small" onClick={() => explain(node.id)}>
              <Sparkles size={16} aria-hidden="true" />
              Explain it with AI
            </button>
          ) : (
            <p className="hint">
              AI help is off on this server. The caption, and the words printed in the figure,
              are below.
            </p>
          )}
        </div>
      )}

      {node.labels.length > 0 && (
        <div>
          <h3 className="insight-label">Words printed in the figure</h3>
          {node.labels_from === "ocr" && (
            <p className="hint">Read from the picture by text recognition; check against the image.</p>
          )}
          <ul className="token-list" role="list">
            {node.labels.slice(0, 40).map((label, i) => (
              <li key={i}>{label}</li>
            ))}
          </ul>
          {node.labels.length > 40 && <p className="hint">And {node.labels.length - 40} more.</p>}
        </div>
      )}

      {node.region_detected && (
        <Link className="button button-outline button-small" href={`/documents/${documentId}/figures/${node.id}`}>
          <ScanSearch size={16} aria-hidden="true" />
          Explore its structure
        </Link>
      )}
    </>
  );
}

function EquationInsight({ node }: { node: EquationNode }) {
  const tex = node.tex || node.latex?.text || null;
  return (
    <>
      <div>
        <h3 className="insight-label">In words</h3>
        <p className="insight-spoken">{node.spoken}</p>
      </div>
      {node.symbols.length > 0 && (
        <div>
          <h3 className="insight-label">Symbols</h3>
          <dl className="terms">
            {node.symbols.map((s, i) => (
              <div key={i}>
                <dt>{s.symbol}</dt>
                <dd>{s.meaning}</dd>
              </div>
            ))}
          </dl>
        </div>
      )}
      {node.explanation && (
        <div className="ai-content">
          <p className="ai-badge">
            <Sparkles size={13} aria-hidden="true" /> Explained by AI · may contain mistakes
          </p>
          <p>{node.explanation.text}</p>
        </div>
      )}
      <p className="hint">
        {node.mathml
          ? "Rebuilt from where the symbols sit on the page, and shown as real math your screen reader can read."
          : "This one could not be rebuilt from the page, so it is shown as text. Compare with the original."}
      </p>
      {tex && <CopyButton text={tex} label="Copy LaTeX" />}
    </>
  );
}

function TableInsight({ node }: { node: TableNode }) {
  const columns = Math.max(node.header.length, ...node.rows.map((r) => r.length), 0);
  const caption = captionBody(node.caption);
  return (
    <>
      {caption && <p className="insight-caption">{caption}</p>}
      {node.structure_detected ? (
        <p>
          {node.rows.length} {node.rows.length === 1 ? "row" : "rows"} and {columns}{" "}
          {columns === 1 ? "column" : "columns"}
          {node.header.length > 0 && <>: {node.header.filter(Boolean).join(", ")}</>}.
        </p>
      ) : (
        <p>The rows and columns of this table could not be recovered.</p>
      )}
      <p className="hint">
        Values are shown exactly as printed. Sorting a column only reorders rows.
      </p>
    </>
  );
}

function Mentions({ nodeId }: { nodeId: string }) {
  const { mentions } = useStudy();
  const found = mentions[nodeId] ?? [];
  if (found.length === 0) return null;
  return (
    <div>
      <h3 className="insight-label">Mentioned in the text</h3>
      <ul className="mention-list" role="list">
        {found.map((m) => (
          <li key={m.id}>
            <a href={`#${m.id}`}>
              “{m.snippet}”
              <ArrowUpRight size={14} aria-hidden="true" />
            </a>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Provenance({ node }: { node: IRNode }) {
  const { documentId } = useStudy();
  const source = node.source[0];
  const sure = node.confidence >= 0.8 ? "High" : node.confidence >= 0.6 ? "Medium" : "Low";
  return (
    <div>
      <h3 className="insight-label">Where it comes from</h3>
      <dl className="facts">
        {source && (
          <div>
            <dt>Source</dt>
            <dd>
              <a href={sourcePageHref(documentId, source)}>Page {source.page} of the original</a>
            </dd>
          </div>
        )}
        <div>
          <dt>Read from</dt>
          <dd>{node.origin === "ocr" ? "Text recognition (OCR) of a scanned page" : "The PDF’s own text and drawings"}</dd>
        </div>
        <div>
          <dt>Confidence</dt>
          <dd>
            {sure} ({Math.round(node.confidence * 100)}%)
            {"caption" in node && !node.caption && " · no caption was found"}
          </dd>
        </div>
      </dl>
    </div>
  );
}
