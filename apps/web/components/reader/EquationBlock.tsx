import temml from "temml";

import { sourcePageHref } from "@/lib/api";
import type { EquationNode } from "@/lib/ir";

import { AskButton, ExplainButton } from "./BlockActions";
import { FeedbackForm } from "./FeedbackForm";
import { blockLabel } from "./labels";
import { AiContent } from "./shared";

/**
 * A displayed equation, set like math in a book: centered, with its number
 * at the right.
 *
 * Screen readers hear the spoken form (or navigate the MathML when the
 * notation was transcribed). Everything else (the words, the caveat about PDF
 * text, the original, an explanation) waits quietly under "More about this".
 */
export function EquationBlock({ node, documentId }: { node: EquationNode; documentId: string }) {
  const label = blockLabel(node);
  const source = node.source[0];
  const mathml = node.latex ? renderMath(node.latex.text) : "";

  return (
    <div id={node.id} className="equation" role="group" aria-label={label}>
      <div className="equation-row">
        {mathml ? (
          // Temml produces MathML, which browsers and screen readers understand natively.
          <div className="equation-math" dangerouslySetInnerHTML={{ __html: mathml }} />
        ) : (
          <div className="equation-math">
            <span role="math" aria-label={node.spoken} className="math-text">
              {prettyMath(node.text)}
            </span>
          </div>
        )}
        {node.number && (
          <span className="equation-number" aria-hidden="true">
            ({node.number})
          </span>
        )}
      </div>

      {node.explanation && (
        <AiContent generated={node.explanation}>
          <p>{node.explanation.text}</p>
          {node.symbols.length > 0 && (
            <dl className="terms">
              {node.symbols.map((s, i) => (
                <div key={i}>
                  <dt>{s.symbol}</dt>
                  <dd>{s.meaning}</dd>
                </div>
              ))}
            </dl>
          )}
        </AiContent>
      )}

      <div className="block-actions">
        <ExplainButton nodeId={node.id} />
        <AskButton nodeId={node.id} />
        <details className="inline-details">
          <summary>In words</summary>
          <p>{node.spoken}</p>
          {!node.latex && (
            <p className="hint">
              Read from the PDF’s text, which can lose fractions and exponents. Compare with the
              original if something looks off.
            </p>
          )}
        </details>
        {source && (
          <a className="text-button" href={sourcePageHref(documentId, source)}>
            Original page {source.page}
          </a>
        )}
        <FeedbackForm documentId={documentId} nodeId={node.id} what={label.toLowerCase()} />
      </div>
    </div>
  );
}

/** Set single-letter variables in italics, as math is typeset. Text is unchanged. */
function prettyMath(text: string): React.ReactNode[] {
  return text.split(/(\b[A-Za-z]\b)/).map((part, i) =>
    /^[A-Za-z]$/.test(part) ? <i key={i}>{part}</i> : <span key={i}>{part}</span>,
  );
}

function renderMath(latex: string): string {
  try {
    return temml.renderToString(latex, { displayMode: true, throwOnError: false, annotate: true });
  } catch {
    return "";
  }
}
