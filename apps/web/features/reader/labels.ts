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

/**
 * What to call a figure: its caption, or else the title printed inside it
 * (read from the picture), marked as such.
 */
export function figureCaption(node: { caption: string | null; title?: string | null }): string | null {
  const caption = captionBody(node.caption);
  if (caption) return caption;
  return node.title ? `${node.title} (title printed in the figure)` : null;
}

/** How the words listed for a figure were found, said plainly. */
export function figureWordsNote(node: { labels: string[]; labels_from?: string }): string {
  if (node.labels_from === "not_read") {
    return "This figure is a picture. Any words drawn into it are not listed, because text recognition is not installed on this server.";
  }
  if (node.labels.length === 0) {
    return "No text was found inside this figure (it may be a picture, or a drawing with its words outlined).";
  }
  if (node.labels_from === "ocr") {
    return "Read from the picture by text recognition: a letter or number may be misread, so check against the image.";
  }
  return "Read from the PDF’s own text, so spelling and numbers are exact.";
}

/** Short name used in lists: "Figure 3: Training loss falls…". */
export function blockName(node: IRNode): string {
  const label = blockLabel(node);
  const caption =
    node.type === "figure" ? node.title && !node.caption ? node.title : captionBody(node.caption)
      : "caption" in node ? captionBody(node.caption) : null;
  if (caption) return `${label}: ${truncate(caption, 60)}`;
  if (node.type === "equation") return `${label}: ${truncate(node.text, 40)}`;
  return label;
}

function truncate(text: string, max: number): string {
  return text.length > max ? `${text.slice(0, max - 1).trimEnd()}…` : text;
}
