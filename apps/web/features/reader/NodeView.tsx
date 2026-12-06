/**
 * Renders one IR node as semantic HTML. One case per node type.
 */

import { sourcePageHref } from "@/lib/api";
import type { IRNode } from "@/lib/ir";

import { CodeBlock } from "./code/CodeBlock";
import { EquationBlock } from "./EquationBlock";
import { FigureBlock } from "./FigureBlock";
import { Passage } from "./Passage";
import { ReferenceList } from "./References";
import { TableBlock } from "./TableBlock";

export function NodeView({ node, documentId }: { node: IRNode; documentId: string }) {
  switch (node.type) {
    case "heading": {
      const Tag = `h${Math.min(6, Math.max(2, node.level))}` as "h2";
      return (
        <Tag id={node.id}>
          {node.number && <span className="heading-number">{node.number} </span>}
          {node.text}
        </Tag>
      );
    }

    case "paragraph":
      return (
        <Passage
          nodeId={node.id}
          text={node.text}
          marks={node.marks}
          className={node.role === "body" ? undefined : node.role}
        />
      );

    case "list": {
      if (node.role === "references") return <ReferenceList nodeId={node.id} />;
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
          <span>Page {node.page}</span>
        </p>
      );

    case "notice":
      return (
        <div id={node.id} className="notice" role="note">
          <p>
            {node.text}{" "}
            {node.source[0] && (
              <a href={sourcePageHref(documentId, node.source[0])}>
                View page {node.source[0].page}
              </a>
            )}
          </p>
        </div>
      );

    case "figure":
      return <FigureBlock node={node} documentId={documentId} />;
    case "table":
      return <TableBlock node={node} documentId={documentId} />;
    case "equation":
      return <EquationBlock node={node} documentId={documentId} />;
    case "code":
      if (node.role === "output") {
        // What the code printed when the document was made: kept as it was.
        return (
          <figure id={node.id} className="code-printed">
            <figcaption>Printed output</figcaption>
            <pre tabIndex={0} aria-label="Printed output">
              {node.text}
            </pre>
          </figure>
        );
      }
      return <CodeBlock node={node} documentId={documentId} />;
  }
}
