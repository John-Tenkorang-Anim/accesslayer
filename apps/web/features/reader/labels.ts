import type { IRNode } from "@/lib/ir";

const KIND: Record<string, string> = { figure: "Figure", table: "Table", equation: "Equation" };

/** "Figure 3", "Table 1", or "Figure (unnumbered)". */
export function blockLabel(node: IRNode): string {
  const kind = KIND[node.type] ?? "Item";
  const number = "number" in node ? node.number : null;
  return number ? `${kind} ${number}` : `${kind} (unnumbered)`;
}

/** Caption without its "Figure 3:" prefix, since the label already says it. */
export function captionBody(caption: string | null): string | null {
  if (!caption) return null;
  return caption.replace(/^(fig(ure)?|table|tab)\.?\s*[\dIVX]+[a-z]?\s*[:.|—–-]\s*/i, "") || null;
}

/** Short name used in lists: "Figure 3: Training loss falls…". */
export function blockName(node: IRNode): string {
  const label = blockLabel(node);
  const caption = "caption" in node ? captionBody(node.caption) : null;
  if (caption) return `${label}: ${truncate(caption, 60)}`;
  if (node.type === "equation") return `${label}: ${truncate(node.text, 40)}`;
  return label;
}

function truncate(text: string, max: number): string {
  return text.length > max ? `${text.slice(0, max - 1).trimEnd()}…` : text;
}
