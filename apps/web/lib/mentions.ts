/**
 * Where the text refers to a figure, table or equation ("as Fig. 4 shows").
 *
 * Found by matching the block's printed number in the paragraphs, so it is
 * exact text from the document, not an inference. Used to show "Mentioned in
 * the text" next to a figure, and to link back from the Visual Explorer.
 */

import type { IRNode, SemanticDocument } from "./ir";

export type Mention = { id: string; snippet: string };

const PATTERNS: Record<string, (n: string) => RegExp> = {
  figure: (n) => new RegExp(`\\b(?:fig(?:ure)?s?\\.?)\\s*${n}(?![\\w.]\\d)\\b`, "i"),
  table: (n) => new RegExp(`\\btables?\\.?\\s*${n}\\b`, "i"),
  equation: (n) => new RegExp(`\\b(?:eqs?\\.?|equations?)\\s*\\(?${n}\\)?(?![\\w.]\\d)`, "i"),
};

export function findMentions(ir: SemanticDocument): Record<string, Mention[]> {
  const paragraphs = ir.nodes.filter(
    (n): n is Extract<IRNode, { type: "paragraph" }> => n.type === "paragraph",
  );
  const out: Record<string, Mention[]> = {};
  for (const node of ir.nodes) {
    const make = PATTERNS[node.type];
    const number = "number" in node ? node.number : null;
    if (!make || !number) continue;
    // A numbered system ("47a–47h") is mentioned by any of its rows' numbers.
    const rows = node.type === "equation" ? (node.row_numbers ?? []).filter((n): n is string => !!n) : [];
    const escape = (n: string) => n.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const pattern = make(rows.length ? `(?:${rows.map(escape).join("|")})` : escape(number));
    const found: Mention[] = [];
    for (const p of paragraphs) {
      const match = pattern.exec(p.text);
      if (match) found.push({ id: p.id, snippet: around(p.text, match.index, match[0].length) });
      if (found.length >= 6) break;
    }
    if (found.length) out[node.id] = found;
  }
  return out;
}

/** Abbreviations whose full stop does not end a sentence. */
const ABBREVIATION = /\b(?:fig|figs|eq|eqs|e\.g|i\.e|cf|vs|al|sec|ref|refs|no|approx|resp)\.$/i;

/** Sentence ends at or after/before a position (". " not after an abbreviation). */
function sentenceBreaks(text: string): number[] {
  const breaks: number[] = [];
  const re = /[.!?]\s+/g;
  for (let m = re.exec(text); m; m = re.exec(text)) {
    if (!ABBREVIATION.test(text.slice(Math.max(0, m.index - 8), m.index + 1))) {
      breaks.push(m.index + m[0].length);
    }
  }
  return breaks;
}

/** The sentence holding the match, trimmed to about 180 characters. */
function around(text: string, start: number, length: number): string {
  const breaks = sentenceBreaks(text);
  const sentenceStart = Math.max(0, ...breaks.filter((b) => b <= start));
  const after = breaks.find((b) => b > start + length);
  const sentenceEnd = after === undefined ? text.length : after;
  let snippet = text.slice(sentenceStart, sentenceEnd).trim();
  if (snippet.length > 180) {
    const offset = start - sentenceStart;
    const from = Math.max(0, offset - 70);
    snippet = `${from > 0 ? "…" : ""}${snippet.slice(from, from + 170).trim()}…`;
  }
  return snippet;
}
