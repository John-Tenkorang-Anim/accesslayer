/**
 * The Visual Explorer for one figure.
 *
 * The original figure stays on screen for comparison while you go through
 * what is known about it, one part at a time:
 *   description (AI-written only if it exists, and labeled) · the elements
 *   printed in it · where the text mentions it · where it came from ·
 *   how sure the extraction is · what could not be recovered.
 *
 * Everything shown is either read from the document or clearly marked as
 * AI-written. Nothing is invented to fill a gap; gaps are stated.
 */

import { ArrowLeft, ArrowUpRight, FileText, Sparkles } from "lucide-react";
import Link from "next/link";

import { FigureImage } from "@/features/reader/FigureImage";
import { blockLabel, captionBody } from "@/features/reader/labels";
import { figureUrl, sourcePageHref } from "@/lib/api";
import type { FigureNode } from "@/lib/ir";
import type { Mention } from "@/lib/mentions";

const NUMBER = /^[-−+]?(\d+([.,]\d+)?|\.\d+)(e[-−+]?\d+)?\s*%?$/i;

export function FigureExplorer({
  documentId,
  documentTitle,
  figure,
  mentions,
  mediaType,
}: {
  documentId: string;
  documentTitle: string;
  figure: FigureNode;
  mentions: Mention[];
  mediaType: string | null;
}) {
  const label = blockLabel(figure);
  const caption = captionBody(figure.caption);
  const source = figure.source[0];
  // A label made only of numbers ("12 14 16 18") is a row of tick values.
  const isNumbers = (l: string) => l.trim().split(/\s+/).every((t) => NUMBER.test(t));
  const numbers = figure.labels.filter(isNumbers);
  const words = figure.labels.filter((l) => !isNumbers(l));
  const kind =
    mediaType === "image/svg+xml"
      ? "A vector drawing taken from the PDF itself (sharp at any zoom; its text is real text)"
      : mediaType
        ? "The original picture embedded in the PDF, at full resolution"
        : "Taken from the PDF itself";
  const sure = figure.confidence >= 0.8 ? "High" : figure.confidence >= 0.6 ? "Medium" : "Low";

  return (
    <div className="explorer">
      <nav aria-label="Breadcrumb" className="breadcrumb">
        <ol role="list">
          <li>
            <Link href="/explorer">Visual explorer</Link>
          </li>
          <li>
            <Link href={`/documents/${documentId}`}>{documentTitle}</Link>
          </li>
          <li>
            <span aria-current="page">{label}</span>
          </li>
        </ol>
      </nav>

      <div className="explorer-layout">
        <section className="explorer-figure" aria-labelledby="explorer-title">
          <h1 id="explorer-title">
            {label}
            <span className="explorer-subtitle">{caption ?? "No caption was found for this figure."}</span>
          </h1>
          <figure className="figure figure-explorer" aria-labelledby="explorer-title">
            <FigureImage
              src={figureUrl(documentId, figure.id)}
              alt={figure.description?.text ?? `${label}. ${caption ?? ""}`}
              label={label}
              caption={null}
              actions={
                <Link className="tool-button" href={`/documents/${documentId}#${figure.id}`}>
                  <ArrowLeft size={16} aria-hidden="true" />
                  Back to the document
                </Link>
              }
              more={
                source && (
                  <a className="tool-button" href={sourcePageHref(documentId, source)}>
                    <FileText size={16} aria-hidden="true" />
                    Original page {source.page}
                  </a>
                )
              }
            />
          </figure>
        </section>

        <div className="explorer-facts">
          <section className="card" aria-labelledby="desc-heading">
            <h2 id="desc-heading">Description</h2>
            {figure.description ? (
              <div className="ai-content">
                <p className="ai-badge">
                  <Sparkles size={13} aria-hidden="true" /> Described by AI · may contain mistakes
                </p>
                <h3 className="insight-label">Concise</h3>
                <p>{figure.description.text}</p>
                {figure.description.detail && (
                  <>
                    <h3 className="insight-label">Detailed</h3>
                    <p>{figure.description.detail}</p>
                  </>
                )}
                <p className="ai-note">{figure.description.model}</p>
              </div>
            ) : (
              <p>
                No description has been written for this figure yet. Its caption is above, and
                the words printed inside it are listed below. In the reader, “Describe figure”
                can explain it with AI when AI help is turned on.
              </p>
            )}
          </section>

          <section className="card" aria-labelledby="elements-heading">
            <h2 id="elements-heading">Elements printed in the figure</h2>
            {figure.labels.length === 0 ? (
              <p>No text was found inside this figure (it may be a picture, or a drawing with its words outlined).</p>
            ) : (
              <>
                <p className="hint">
                  Read from the PDF’s own text, so spelling and numbers are exact. Their roles
                  (axis, legend, label) are sorted by form only: numbers apart from words.
                </p>
                {words.length > 0 && (
                  <>
                    <h3 className="insight-label">
                      Words <span className="toc-count">{words.length}</span>
                    </h3>
                    <ul className="token-list" role="list">
                      {words.map((w, i) => (
                        <li key={i}>{w}</li>
                      ))}
                    </ul>
                  </>
                )}
                {numbers.length > 0 && (
                  <>
                    <h3 className="insight-label">
                      Numbers <span className="toc-count">{numbers.length}</span>
                    </h3>
                    <ul className="token-list token-list-numbers" role="list">
                      {numbers.map((n, i) => (
                        <li key={i}>{n}</li>
                      ))}
                    </ul>
                  </>
                )}
              </>
            )}
          </section>

          <section className="card" aria-labelledby="mentions-heading">
            <h2 id="mentions-heading">Mentioned in the text</h2>
            {mentions.length === 0 ? (
              <p>The text does not refer to this figure by its number.</p>
            ) : (
              <ul className="mention-list" role="list">
                {mentions.map((m) => (
                  <li key={m.id}>
                    <Link href={`/documents/${documentId}#${m.id}`}>
                      “{m.snippet}”
                      <ArrowUpRight size={14} aria-hidden="true" />
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="card" aria-labelledby="source-heading">
            <h2 id="source-heading">Source and certainty</h2>
            <dl className="facts">
              <div>
                <dt>Document</dt>
                <dd>{documentTitle}</dd>
              </div>
              {source && (
                <div>
                  <dt>Page</dt>
                  <dd>
                    <a href={sourcePageHref(documentId, source)}>Page {source.page}</a>, region{" "}
                    {Math.round(source.bbox.x0)}, {Math.round(source.bbox.y0)} to {Math.round(source.bbox.x1)},{" "}
                    {Math.round(source.bbox.y1)} (points)
                  </dd>
                </div>
              )}
              <div>
                <dt>Image</dt>
                <dd>{kind}</dd>
              </div>
              <div>
                <dt>Confidence</dt>
                <dd>
                  {sure} ({Math.round(figure.confidence * 100)}%)
                  {!figure.caption && "; no caption was found, so the figure may be unlabeled or mis-paired"}
                </dd>
              </div>
              {figure.description && figure.description.uncertain.length > 0 && (
                <div>
                  <dt>The AI was not sure about</dt>
                  <dd>{figure.description.uncertain.join("; ")}</dd>
                </div>
              )}
            </dl>
          </section>

          <section className="card" aria-labelledby="data-heading">
            <h2 id="data-heading">Underlying data</h2>
            <p>
              Not recovered. AccessLayer does not yet read values from the shapes of a chart, and
              it will not estimate them. The numbers above are the ones printed in the figure.
            </p>
          </section>
        </div>
      </div>
    </div>
  );
}
