import temml from "temml";

import type { EquationNode } from "@/lib/ir";

import { FeedbackForm } from "./FeedbackForm";
import { blockLabel } from "./labels";
import { AiContent, ViewOriginal } from "./shared";

/**
 * An equation, in layers of decreasing certainty:
 *
 * 1. "Read aloud": a rule-based spoken form of the extracted text.
 * 2. "As printed in the PDF text": the exact extracted characters.
 * 3. (AI, optional) the notation transcribed from the image, rendered as
 *    MathML so screen readers can navigate it, plus a plain-language
 *    explanation and symbol meanings.
 * 4. The original image.
 *
 * The AI layer never replaces 1 and 2; it sits beside them, labeled.
 */
export function EquationBlock({ node, documentId }: { node: EquationNode; documentId: string }) {
  const label = blockLabel(node);
  const labelId = `${node.id}-label`;

  return (
    <div id={node.id} className="block" role="group" aria-labelledby={labelId}>
      <p id={labelId} className="block-label">
        {label}
      </p>
      <p>
        <span className="field-label">Read aloud: </span>
        {node.spoken}
      </p>
      <p>
        <span className="field-label">As printed in the PDF text: </span>
        <code className="exact-math">{node.text}</code>
      </p>
      <p className="hint">
        PDF text often loses fractions, superscripts and subscripts. Compare with the original.
      </p>

      {node.latex && (
        <AiContent generated={node.latex}>
          <p className="field-label">Notation read from the image</p>
          <div
            className="math-render"
            // Temml produces MathML, which browsers and screen readers understand natively.
            dangerouslySetInnerHTML={{ __html: renderMath(node.latex.text) }}
          />
        </AiContent>
      )}

      {node.explanation && (
        <details>
          <summary>Explain this equation</summary>
          <AiContent generated={node.explanation}>
            <p>{node.explanation.text}</p>
            {node.symbols.length > 0 && (
              <dl>
                {node.symbols.map((s, i) => (
                  <div key={i}>
                    <dt>
                      <code>{s.symbol}</code>
                    </dt>
                    <dd>{s.meaning}</dd>
                  </div>
                ))}
              </dl>
            )}
          </AiContent>
        </details>
      )}

      <ViewOriginal documentId={documentId} source={node.source[0]} what="equation" />
      <FeedbackForm documentId={documentId} nodeId={node.id} what={label.toLowerCase()} />
    </div>
  );
}

function renderMath(latex: string): string {
  try {
    return temml.renderToString(latex, { displayMode: true, throwOnError: false, annotate: true });
  } catch {
    return "";
  }
}
