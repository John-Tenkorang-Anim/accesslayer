import { ScanSearch } from "lucide-react";
import Link from "next/link";

import { figureUrl, sourcePageHref } from "@/lib/api";
import type { FigureNode } from "@/lib/ir";

import { AskButton, ExplainButton, InsightButton } from "./BlockActions";
import { BlockMore } from "./BlockMore";
import { FeedbackForm } from "./FeedbackForm";
import { FigureImage } from "./FigureImage";
import { blockLabel, figureCaption } from "./labels";

/**
 * A figure, presented the way a well-made book presents one: the figure
 * itself, scaled to the column, then its caption, then what you can do with
 * it (describe it, explore its structure, open it full size).
 *
 * The image is the real figure (vector SVG or the original picture), not a
 * screenshot of the page. An AI description, when one was made, is labeled
 * as AI-written; the "Figure descriptions" preference picks concise or
 * detailed.
 */
export function FigureBlock({ node, documentId }: { node: FigureNode; documentId: string }) {
  const label = blockLabel(node);
  const caption = figureCaption(node);
  const captionId = `${node.id}-caption`;
  const source = node.source[0];
  const alt =
    node.description?.text ??
    (!node.caption && node.title ? `${label}: ${node.title}.` : `${label}. The caption below describes it.`);

  return (
    <figure id={node.id} className="figure" aria-labelledby={captionId}>
      {!node.region_detected && (
        <p className="figure-missing">
          The figure itself could not be separated from the page.{" "}
          {source && <a href={sourcePageHref(documentId, source)}>See it on page {source.page}</a>}
        </p>
      )}
      <FigureImage
        src={node.region_detected ? figureUrl(documentId, node.id) : null}
        alt={alt}
        label={label}
        caption={
          <figcaption id={captionId}>
            <span className="figure-label">{label}.</span> {caption ?? "No caption was found for this figure."}
            {node.description && (
              <span className="figure-description">
                <span className="ai-tag">AI description</span>{" "}
                {/* The concise description is already the image's text alternative. */}
                <span className="desc-concise" aria-hidden="true">
                  {node.description.text}
                </span>
                {node.description.detail && (
                  <span className="desc-detailed">{node.description.detail}</span>
                )}
              </span>
            )}
          </figcaption>
        }
        actions={
          <>
            <InsightButton nodeId={node.id} label="Describe figure" />
            {node.region_detected && (
              <Link className="tool-button" href={`/documents/${documentId}/figures/${node.id}`}>
                <ScanSearch size={16} aria-hidden="true" />
                Explore structure
              </Link>
            )}
          </>
        }
        more={
          <BlockMore label={label}>
            <ExplainButton nodeId={node.id} />
            <AskButton nodeId={node.id} />
            {node.labels.length > 0 && (
              <details className="inline-details">
                <summary>Words in the figure</summary>
                {node.labels_from === "ocr" && <p className="hint">Read by text recognition; may contain misreadings.</p>}
                <p className="figure-words">{node.labels.join(" · ")}</p>
              </details>
            )}
            {source && (
              <a className="text-button" href={sourcePageHref(documentId, source)}>
                Original page {source.page}
              </a>
            )}
            <FeedbackForm documentId={documentId} nodeId={node.id} what={label.toLowerCase()} />
          </BlockMore>
        }
      />
    </figure>
  );
}
