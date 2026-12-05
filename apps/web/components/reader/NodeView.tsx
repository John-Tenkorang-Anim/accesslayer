/**
 * Renders one IR node as semantic HTML. One case per node type.
 */

import { sourcePageHref } from "@/lib/api";
import type { IRNode, SourceRef } from "@/lib/ir";

import { EquationBlock } from "./EquationBlock";
import { FigureBlock } from "./FigureBlock";
import { TableBlock } from "./TableBlock";

export function NodeView({ node, documentId }: { node: IRNode; documentId: string }) {
  switch (node.type) {
    case "heading": {
      const Tag = `h${Math.min(6, Math.max(2, node.level))}` as "h2";
      return (
        <Tag id={node.id}>
          {node.number && <span>{node.number} </span>}
          {node.text}
        </Tag>
      );
    }

    case "paragraph":
      return (
        <>
          <p id={node.id} className={node.role === "body" ? undefined : node.role}>
            {node.text}
          </p>
          <SourceLink documentId={documentId} source={node.source[0]} />
        </>
      );

    case "list": {
      if (node.role === "references") {
        return (
          <ol id={node.id} className="references keep-markers" aria-label="References">
            {node.items.map((item, i) => (
              <li key={i}>{item}</li>
            ))}
          </ol>
        );
      }
      // Ordered items keep their printed markers ("(a)", "1."), so hide the
      // browser's own numbering to avoid "1. (a) …".
      const List = node.ordered ? "ol" : "ul";
      return (
        <List id={node.id} className={node.ordered ? "keep-markers" : undefined}>
          {node.items.map((item, i) => (
            <li key={i}>{item}</li>
          ))}
        </List>
      );
    }

    case "footnote":
      return (
        <p id={node.id} className="footnote">
          <span className="visually-hidden">Footnote </span>
          {node.marker && <sup>{node.marker}</sup>} {node.text}
        </p>
      );

    case "page_marker":
      return (
        <p id={`page-${node.page}`} className="page-marker">
          Page {node.page} of the original
        </p>
      );

    case "notice":
      return (
        <div id={node.id} className="notice" role="note">
          <p>{node.text}</p>
          {node.source[0] && (
            <p>
              <a href={sourcePageHref(documentId, node.source[0])}>
                View page {node.source[0].page} of the original
              </a>
            </p>
          )}
        </div>
      );

    case "figure":
      return <FigureBlock node={node} documentId={documentId} />;
    case "table":
      return <TableBlock node={node} documentId={documentId} />;
    case "equation":
      return <EquationBlock node={node} documentId={documentId} />;
  }
}

function SourceLink({ documentId, source }: { documentId: string; source?: SourceRef }) {
  if (!source) return null;
  return (
    <a className="source-link" href={sourcePageHref(documentId, source)}>
      Original: page {source.page}
    </a>
  );
}
