import { figureUrl, sourcePageHref } from "@/lib/api";
import type { FigureNode } from "@/lib/ir";

import { AskButton, ExplainButton } from "./BlockActions";
import { BlockMore } from "./BlockMore";
import { FeedbackForm } from "./FeedbackForm";
import { FigureImage } from "./FigureImage";
import { blockLabel, captionBody } from "./labels";
import { AiContent } from "./shared";

/**
 * A figure, presented the way a well-made book presents one: the figure
 * itself, large, then its caption. The image is the real figure (vector SVG or
 * the original picture), not a screenshot of the page.
 *
 * Under it, quietly: an AI description if one was made, the words printed
 * inside the figure, and actions (explain, ask, original page, report).
 */
export function FigureBlock({ node, documentId }: { node: FigureNode; documentId: string }) {
  const label = blockLabel(node);
  const caption = captionBody(node.caption);
  const captionId = `${node.id}-caption`;
  const source = node.source[0];
  const alt = node.description?.text ?? `${label}. The caption below describes it.`;

  return (
    <figure id={node.id} className="figure" aria-labelledby={captionId}>
      {node.region_detected ? (
        <FigureImage src={figureUrl(documentId, node.id)} alt={alt} label={label} />
      ) : (
        <p className="figure-missing">
          The figure itself could not be separated from the page.{" "}
          {source && <a href={sourcePageHref(documentId, source)}>See it on page {source.page}</a>}
        </p>
      )}

      <figcaption id={captionId}>
        <span className="figure-label">{label}.</span> {caption ?? "No caption."}
      </figcaption>

      {node.description && (
        <AiContent generated={node.description}>
          <p>{node.description.text}</p>
          {node.description.detail && (
            <details>
              <summary>Full description</summary>
              <p>{node.description.detail}</p>
            </details>
          )}
        </AiContent>
      )}

      <BlockMore label={label}>
        <ExplainButton nodeId={node.id} />
        <AskButton nodeId={node.id} />
        {node.labels.length > 0 && (
          <details className="inline-details">
            <summary>Words in the figure</summary>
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
    </figure>
  );
}
