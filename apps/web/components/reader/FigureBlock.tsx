import type { FigureNode } from "@/lib/ir";

import { FeedbackForm } from "./FeedbackForm";
import { blockLabel, captionBody } from "./labels";
import { AiContent, ViewOriginal } from "./shared";

/**
 * A figure: caption (exact, from the PDF), then the AI description if the
 * uploader asked for one, then the text printed inside the figure, then the
 * original image. The order puts the most useful, most trustworthy text first.
 */
export function FigureBlock({ node, documentId }: { node: FigureNode; documentId: string }) {
  const label = blockLabel(node);
  const caption = captionBody(node.caption);
  const captionId = `${node.id}-caption`;

  return (
    <figure id={node.id} className="block" aria-labelledby={captionId}>
      <figcaption id={captionId}>
        <span className="block-label">{label}</span>
        {caption ?? "No caption was found for this figure."}
      </figcaption>

      {node.description ? (
        <AiContent generated={node.description}>
          <p>{node.description.text}</p>
          {node.description.detail && (
            <details>
              <summary>Detailed description</summary>
              <p>{node.description.detail}</p>
            </details>
          )}
        </AiContent>
      ) : (
        !caption && (
          <p className="hint">
            There is no description of this figure. Use “View original figure” below.
          </p>
        )
      )}

      {node.labels.length > 0 && (
        <details>
          <summary>Text printed inside the figure</summary>
          <ul>
            {node.labels.map((text, i) => (
              <li key={i}>{text}</li>
            ))}
          </ul>
        </details>
      )}

      {!node.region_detected && (
        <p className="hint">
          AccessLayer found this caption but could not locate the figure itself, so “View
          original” shows the whole page.
        </p>
      )}
      <ViewOriginal
        documentId={documentId}
        source={node.source[0]}
        what="figure"
        wholePage={!node.region_detected}
      />
      <FeedbackForm documentId={documentId} nodeId={node.id} what={label.toLowerCase()} />
    </figure>
  );
}
