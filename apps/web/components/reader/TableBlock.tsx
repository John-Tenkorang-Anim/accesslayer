import type { TableNode } from "@/lib/ir";

import { FeedbackForm } from "./FeedbackForm";
import { blockLabel, captionBody } from "./labels";
import { ViewOriginal } from "./shared";

/**
 * A table, rendered two ways from the same cells:
 *
 * - Grid: a real <table> with column headers (scope="col") and the first
 *   column as row headers (scope="row"), so screen readers announce the
 *   header with every cell.
 * - List: one row at a time as "header: value" pairs, easier with
 *   magnification or when a table is too wide.
 *
 * The "Show tables as" reading setting picks one (CSS hides the other).
 * Cell values are shown exactly as extracted, never rewritten.
 */
export function TableBlock({ node, documentId }: { node: TableNode; documentId: string }) {
  const label = blockLabel(node);
  const caption = captionBody(node.caption);
  const captionId = `${node.id}-caption`;
  const columns = Math.max(node.header.length, ...node.rows.map((r) => r.length), 0);
  const header = Array.from({ length: columns }, (_, i) => node.header[i] || `Column ${i + 1}`);

  return (
    <figure id={node.id} className="block" aria-labelledby={captionId}>
      <figcaption id={captionId}>
        <span className="block-label">{label}</span>
        {caption ?? "Table without a caption"}
      </figcaption>

      {node.structure_detected ? (
        <>
          <p className="hint">
            {node.rows.length} {node.rows.length === 1 ? "row" : "rows"}, {columns} columns:{" "}
            {header.join(", ")}.
          </p>

          <div
            className="table-scroll table-grid-view"
            role="region"
            aria-labelledby={captionId}
            tabIndex={0}
          >
            <table aria-labelledby={captionId}>
              <thead>
                <tr>
                  {header.map((name, i) => (
                    <th key={i} scope="col">
                      {name}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {node.rows.map((row, r) => (
                  <tr key={r}>
                    {header.map((_, c) =>
                      c === 0 ? (
                        <th key={c} scope="row">
                          {row[c] ?? ""}
                        </th>
                      ) : (
                        <td key={c}>{row[c] ?? ""}</td>
                      ),
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <ol className="table-list-view">
            {node.rows.map((row, r) => (
              <li key={r}>
                <span className="visually-hidden">Row {r + 1}: </span>
                <dl>
                  {header.map((name, c) => (
                    <div key={c} style={{ display: "contents" }}>
                      <dt>{name}</dt>
                      <dd>{row[c] || "(empty)"}</dd>
                    </div>
                  ))}
                </dl>
              </li>
            ))}
          </ol>
        </>
      ) : (
        <p className="notice">
          AccessLayer found this table’s caption but could not recover its rows and columns. The
          original below shows the whole page it is on.
        </p>
      )}

      <ViewOriginal
        documentId={documentId}
        source={node.source[0]}
        what="table"
        wholePage={!node.structure_detected}
      />
      <FeedbackForm documentId={documentId} nodeId={node.id} what={label.toLowerCase()} />
    </figure>
  );
}
