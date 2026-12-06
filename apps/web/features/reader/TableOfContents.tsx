/**
 * The document's outline, in the sidebar: nested section links, then quick
 * lists of figures, tables and equations with their counts (common tasks:
 * "find Table 2", "go to Equation 7"), and the references.
 */

import { BookMarked, Image as ImageIcon, Sigma, Table2 } from "lucide-react";

import type { HeadingNode, IRNode, SemanticDocument } from "@/lib/ir";

import { CollapseOnSmallScreens } from "./CollapseOnSmallScreens";
import { HideContentsButton } from "./ContentsToggle";
import { blockName } from "./labels";

type TreeItem = { heading: HeadingNode; children: TreeItem[] };

/** Nest headings by level so screen readers announce list depth. */
function buildTree(headings: HeadingNode[]): TreeItem[] {
  const root: TreeItem[] = [];
  const stack: TreeItem[] = [];
  for (const heading of headings) {
    const item: TreeItem = { heading, children: [] };
    while (stack.length && stack[stack.length - 1].heading.level >= heading.level) stack.pop();
    (stack.length ? stack[stack.length - 1].children : root).push(item);
    stack.push(item);
  }
  return root;
}

function Tree({ items }: { items: TreeItem[] }) {
  // Headings carry their own printed numbers ("2.1"), so the list shows no markers.
  return (
    <ol className="plain-list">
      {items.map(({ heading, children }) => (
        <li key={heading.id}>
          <a href={`#${heading.id}`}>
            {heading.number && <span className="toc-number">{heading.number}</span>}
            <span>{heading.text}</span>
          </a>
          {children.length > 0 && <Tree items={children} />}
        </li>
      ))}
    </ol>
  );
}

function QuickList({ title, nodes, Icon }: { title: string; nodes: IRNode[]; Icon: typeof Sigma }) {
  if (nodes.length === 0) return null;
  return (
    <details className="toc-quick">
      <summary>
        <Icon size={16} aria-hidden="true" />
        <span>{title}</span>
        <span className="toc-count">{nodes.length}</span>
      </summary>
      <ul>
        {nodes.map((node) => (
          <li key={node.id}>
            <a href={`#${node.id}`}>{blockName(node)}</a>
          </li>
        ))}
      </ul>
    </details>
  );
}

export function TableOfContents({ ir }: { ir: SemanticDocument }) {
  const headings = ir.nodes.filter((n): n is HeadingNode => n.type === "heading");
  const references = ir.nodes.find((n) => n.type === "list" && n.role === "references");
  const referenceCount = references && references.type === "list" ? references.items.length : 0;
  return (
    <nav className="toc" aria-labelledby="contents-heading" id="contents">
      <div className="toc-header">
        <h2 id="contents-heading">Contents</h2>
        <HideContentsButton />
      </div>
      <p className="toc-title">{ir.title}</p>
      {headings.length > 0 ? (
        <CollapseOnSmallScreens summary={`Sections (${headings.length})`}>
          <Tree items={buildTree(headings)} />
        </CollapseOnSmallScreens>
      ) : (
        <p className="hint">No sections were found in this document.</p>
      )}
      <div className="toc-quick-lists">
        <QuickList title="Figures" Icon={ImageIcon} nodes={ir.nodes.filter((n) => n.type === "figure")} />
        <QuickList title="Tables" Icon={Table2} nodes={ir.nodes.filter((n) => n.type === "table")} />
        <QuickList title="Equations" Icon={Sigma} nodes={ir.nodes.filter((n) => n.type === "equation")} />
        {references && (
          <a className="toc-link" href={`#${references.id}`}>
            <BookMarked size={16} aria-hidden="true" />
            <span>References</span>
            <span className="toc-count">{referenceCount}</span>
          </a>
        )}
      </div>
    </nav>
  );
}
