import temml from "temml";

import { sourcePageHref } from "@/lib/api";
import type { EquationNode } from "@/lib/ir";

import { AskButton, ExplainButton } from "./BlockActions";
import { BlockMore } from "./BlockMore";
import { CopyButton } from "./CopyButton";
import { FeedbackForm } from "./FeedbackForm";
import { blockLabel } from "./labels";
import { AiContent } from "./shared";

/**
 * A displayed equation, typeset like math in a book: centered, with its
 * number at the right.
 *
 * The math is MathML rebuilt by the pipeline from where the symbols sit on the
 * page (fractions, sums with limits, sub- and superscripts), so browsers
 * typeset it and screen readers can read and navigate it. Nothing here is a
 * picture of the page. If an equation could not be rebuilt, its text is shown
 * with variables in italics.
 *
 * Everything else (the equation in words, LaTeX to copy, the original page,
 * an explanation) waits behind one quiet "•••" button.
 */
export function EquationBlock({ node, documentId }: { node: EquationNode; documentId: string }) {
  const label = blockLabel(node);
  const source = node.source[0];
  const mathml = node.mathml || (node.latex ? renderMath(node.latex.text) : "");
  const tex = node.tex || node.latex?.text || null;

  return (
    <div id={node.id} className="equation" role="group" aria-label={label}>
      <div className="equation-row">
        {mathml ? (
          // Built by our own pipeline (escaped) or by Temml; both produce plain MathML.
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

      <BlockMore label={label}>
        <ExplainButton nodeId={node.id} />
        <AskButton nodeId={node.id} />
        <details className="inline-details">
          <summary>Say it in words</summary>
          <p>{node.spoken}</p>
          {!mathml && (
            <p className="hint">
              This one could not be rebuilt from the page, so it is shown as plain text. Compare
              with the original if something looks off.
            </p>
          )}
        </details>
        {tex && <CopyButton text={tex} label="Copy LaTeX" />}
        {source && (
          <a className="text-button" href={sourcePageHref(documentId, source)}>
            Original page {source.page}
          </a>
        )}
        <FeedbackForm documentId={documentId} nodeId={node.id} what={label.toLowerCase()} />
      </BlockMore>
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
