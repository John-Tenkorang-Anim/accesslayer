/**
 * A line-by-line difference between two texts (longest common subsequence),
 * for showing what someone changed in a code listing.
 */

export type DiffLine = { kind: "same" | "added" | "removed"; text: string };

export function lineDiff(before: string, after: string): DiffLine[] {
  const a = before.split("\n");
  const b = after.split("\n");
  // Listings are short (a few hundred lines), so the plain O(n·m) table is fine.
  const n = a.length;
  const m = b.length;
  const lcs: number[][] = Array.from({ length: n + 1 }, () => new Array<number>(m + 1).fill(0));
  for (let i = n - 1; i >= 0; i--) {
    for (let j = m - 1; j >= 0; j--) {
      lcs[i][j] = a[i] === b[j] ? lcs[i + 1][j + 1] + 1 : Math.max(lcs[i + 1][j], lcs[i][j + 1]);
    }
  }
  const out: DiffLine[] = [];
  let i = 0;
  let j = 0;
  while (i < n && j < m) {
    if (a[i] === b[j]) {
      out.push({ kind: "same", text: a[i] });
      i++;
      j++;
    } else if (lcs[i + 1][j] >= lcs[i][j + 1]) {
      out.push({ kind: "removed", text: a[i++] });
    } else {
      out.push({ kind: "added", text: b[j++] });
    }
  }
  while (i < n) out.push({ kind: "removed", text: a[i++] });
  while (j < m) out.push({ kind: "added", text: b[j++] });
  return out;
}

/** "2 lines added, 1 removed" */
export function diffSummary(lines: DiffLine[]): string {
  const added = lines.filter((l) => l.kind === "added").length;
  const removed = lines.filter((l) => l.kind === "removed").length;
  const parts = [];
  if (added) parts.push(`${added} ${added === 1 ? "line" : "lines"} added`);
  if (removed) parts.push(`${removed} removed`);
  return parts.join(", ") || "No changes";
}

/** A unified diff as plain text, for sending to the AI. */
export function diffText(lines: DiffLine[]): string {
  return lines
    .map((l) => (l.kind === "added" ? "+ " : l.kind === "removed" ? "- " : "  ") + l.text)
    .join("\n");
}
