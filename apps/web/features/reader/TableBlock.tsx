"use client";

/**
 * A table you can read and work with.
 *
 * - Grid view: a real <table> with column and row headers, so screen readers
 *   announce the header with every cell. Columns sort when you press their
 *   header (aria-sort reports the order).
 * - List view: one row at a time as "header: value" pairs (the "Show tables
 *   as" reading setting picks the view).
 * - Numbers: count, total, average, smallest and largest of each numeric
 *   column; send a column to the workspace to calculate with it; download as CSV.
 *
 * Cell values are always shown exactly as extracted; sorting only reorders rows.
 */

import { ArrowDown, ArrowUp, ArrowUpDown } from "lucide-react";
import { useMemo, useState } from "react";

import { sourcePageHref } from "@/lib/api";
import type { TableNode } from "@/lib/ir";

import { AskButton, ExplainButton, InsightButton } from "./BlockActions";
import { BlockMore } from "./BlockMore";
import { FeedbackForm } from "./FeedbackForm";
import { blockLabel, captionBody } from "./labels";
import { useStudy } from "./StudyContext";

/** "1,234.5" -> 1234.5, "12%" -> 12, "$53,737" -> 53737, "−3" -> -3; null if not a number. */
export function parseNumber(cell: string): number | null {
  const cleaned = cell
    .trim()
    .replace(/[,\s]/g, "")
    .replace(/[−–]/g, "-")
    .replace(/^([-+]?)[$€£¥]/, "$1")
    .replace(/%$/, "");
  if (!/^[-+]?(\d+\.?\d*|\.\d+)(e[-+]?\d+)?$/i.test(cleaned)) return null;
  return Number(cleaned);
}

type Sort = { column: number; direction: "ascending" | "descending" } | null;

export function TableBlock({ node, documentId }: { node: TableNode; documentId: string }) {
  const { sendToWorkspace } = useStudy();
  const [sort, setSort] = useState<Sort>(null);
  const label = blockLabel(node);
  const caption = captionBody(node.caption);
  const captionId = `${node.id}-caption`;
  const source = node.source[0];
  const columns = Math.max(node.header.length, ...node.rows.map((r) => r.length), 0);
  const header = Array.from({ length: columns }, (_, i) => node.header[i] || `Column ${i + 1}`);

  const rows = useMemo(() => {
    if (!sort) return node.rows;
    const factor = sort.direction === "ascending" ? 1 : -1;
    return [...node.rows].sort((a, b) => {
      const [x, y] = [a[sort.column] ?? "", b[sort.column] ?? ""];
      const [nx, ny] = [parseNumber(x), parseNumber(y)];
      if (nx !== null && ny !== null) return (nx - ny) * factor;
      return x.localeCompare(y, undefined, { numeric: true }) * factor;
    });
  }, [node.rows, sort]);

  const stats = useMemo(
    () =>
      header.map((name, c) => {
        const values = node.rows.map((r) => parseNumber(r[c] ?? "")).filter((v) => v !== null);
        if (values.length < 2 || values.length < node.rows.length / 2) return null;
        const sum = values.reduce((a, b) => a + b, 0);
        return {
          name,
          column: c,
          values,
          count: values.length,
          sum,
          mean: sum / values.length,
          min: Math.min(...values),
          max: Math.max(...values),
        };
      }),
    [header, node.rows],
  );
  const numeric = stats.filter((s) => s !== null);
  // Largest size in each numeric column, for the bar under each value.
  const scale = new Map(numeric.map((s) => [s.column, Math.max(...s.values.map(Math.abs)) || 1]));

  function bar(column: number, cell: string) {
    const max = scale.get(column);
    const value = parseNumber(cell);
    if (max === undefined || value === null) return null;
    return (
      <span className="cell-bar" aria-hidden="true">
        <span style={{ width: `${Math.max((Math.abs(value) / max) * 100, 2)}%` }} />
      </span>
    );
  }

  function toggleSort(column: number) {
    setSort((current) =>
      current?.column === column
        ? current.direction === "ascending"
          ? { column, direction: "descending" }
          : null
        : { column, direction: "ascending" },
    );
  }

  function downloadCsv() {
    const escape = (v: string) => (/[",\n]/.test(v) ? `"${v.replace(/"/g, '""')}"` : v);
    const csv = [header, ...node.rows].map((r) => r.map((v) => escape(v ?? "")).join(",")).join("\n");
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    const link = Object.assign(document.createElement("a"), {
      href: url,
      download: `${label.replace(/\W+/g, "-").toLowerCase()}.csv`,
    });
    link.click();
    URL.revokeObjectURL(url);
  }

  return (
    <figure id={node.id} className="table-block" aria-labelledby={captionId}>
      <figcaption id={captionId}>
        <span className="figure-label">{label}.</span> {caption ?? "No caption."}
        {node.structure_detected && (
          <span className="table-size">
            {node.rows.length} {node.rows.length === 1 ? "row" : "rows"} · {columns} columns
          </span>
        )}
      </figcaption>

      {node.structure_detected ? (
        <>
          <div
            className="table-scroll table-grid-view"
            role="region"
            aria-label={`${label}, scrollable`}
            tabIndex={0}
          >
            <table aria-labelledby={captionId}>
              <thead>
                <tr>
                  {header.map((name, i) => (
                    <th
                      key={i}
                      scope="col"
                      aria-sort={sort?.column === i ? sort.direction : undefined}
                      data-numeric={scale.has(i) || undefined}
                      data-sorted={sort?.column === i || undefined}
                    >
                      <button type="button" className="sort-button" onClick={() => toggleSort(i)}>
                        <span>{name}</span>
                        <span className="sort-indicator" aria-hidden="true">
                          {sort?.column !== i ? (
                            <ArrowUpDown size={13} />
                          ) : sort.direction === "ascending" ? (
                            <ArrowUp size={13} />
                          ) : (
                            <ArrowDown size={13} />
                          )}
                        </span>
                      </button>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((row, r) => (
                  <tr key={r}>
                    {header.map((_, c) =>
                      c === 0 ? (
                        <th key={c} scope="row" data-sorted={sort?.column === c || undefined}>
                          {row[c] ?? ""}
                        </th>
                      ) : (
                        <td
                          key={c}
                          data-numeric={parseNumber(row[c] ?? "") !== null || undefined}
                          data-sorted={sort?.column === c || undefined}
                        >
                          {row[c] ?? ""}
                          {bar(c, row[c] ?? "")}
                        </td>
                      ),
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <ol className="table-list-view">
            {rows.map((row, r) => (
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
        <p className="figure-missing">
          The rows and columns of this table could not be recovered.{" "}
          {source && <a href={sourcePageHref(documentId, source)}>See it on page {source.page}</a>}
        </p>
      )}

      <div className="block-toolbar">
        <InsightButton nodeId={node.id} label="Details" />
        <BlockMore label={label}>
        <ExplainButton nodeId={node.id} />
        <AskButton nodeId={node.id} />
        {numeric.length > 0 && (
          <details className="inline-details">
            <summary>Numbers</summary>
            <div className="table-scroll">
              <table className="stats">
                <caption className="visually-hidden">Summary of numeric columns</caption>
                <thead>
                  <tr>
                    <th scope="col">Column</th>
                    <th scope="col">Count</th>
                    <th scope="col">Total</th>
                    <th scope="col">Average</th>
                    <th scope="col">Smallest</th>
                    <th scope="col">Largest</th>
                    <th scope="col">
                      <span className="visually-hidden">Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {numeric.map((s) => (
                    <tr key={s.column}>
                      <th scope="row">{s.name}</th>
                      <td>{s.count}</td>
                      <td>{fmt(s.sum)}</td>
                      <td>{fmt(s.mean)}</td>
                      <td>{fmt(s.min)}</td>
                      <td>{fmt(s.max)}</td>
                      <td>
                        <button
                          type="button"
                          className="text-button"
                          onClick={() =>
                            sendToWorkspace(
                              `# ${label}, ${s.name}\n${variableName(label, s.name)} = [${s.values.join(", ")}]`,
                            )
                          }
                        >
                          Use in workspace
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        )}
        {node.structure_detected && (
          <button type="button" className="text-button" onClick={downloadCsv}>
            Download CSV
          </button>
        )}
        {source && (
          <a className="text-button" href={sourcePageHref(documentId, source)}>
            Original page {source.page}
          </a>
        )}
        <FeedbackForm documentId={documentId} nodeId={node.id} what={label.toLowerCase()} />
        </BlockMore>
      </div>
    </figure>
  );
}

function fmt(n: number): string {
  return Number.isInteger(n) ? n.toLocaleString() : n.toLocaleString(undefined, { maximumFractionDigits: 4 });
}

/** "Table 2", "Accuracy (%)" -> "table2_accuracy" */
function variableName(label: string, column: string): string {
  const clean = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "");
  const name = `${clean(label)}_${clean(column)}`.replace(/^(\d)/, "t$1");
  return name || "values";
}
