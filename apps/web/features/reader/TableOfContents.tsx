/**
 * Contents: nested section links, plus quick lists of figures, tables and
 * equations (common tasks: "find Table 2", "go to Equation 7").
 */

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
            {heading.number ? `${heading.number} ` : ""}
            {heading.text}
          </a>
          {children.length > 0 && <Tree items={children} />}
        </li>
      ))}
    </ol>
  );
}

function QuickList({ title, nodes }: { title: string; nodes: IRNode[] }) {
  if (nodes.length === 0) return null;
  return (
    <details>
      <summary>
        {title} ({nodes.length})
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
  return (
    <nav className="toc" aria-labelledby="contents-heading" id="contents">
      <div className="toc-header">
        <h2 id="contents-heading">Contents</h2>
        <HideContentsButton />
      </div>
      {headings.length > 0 ? (
        <CollapseOnSmallScreens summary={`Sections (${headings.length})`}>
          <Tree items={buildTree(headings)} />
        </CollapseOnSmallScreens>
      ) : (
        <p className="hint">No sections were found in this document.</p>
      )}
      <QuickList title="Figures" nodes={ir.nodes.filter((n) => n.type === "figure")} />
      <QuickList title="Tables" nodes={ir.nodes.filter((n) => n.type === "table")} />
      <QuickList title="Equations" nodes={ir.nodes.filter((n) => n.type === "equation")} />
    </nav>
  );
}
