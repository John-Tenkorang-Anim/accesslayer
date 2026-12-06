/**
 * References and the citations that point at them.
 *
 * In a paper, "[12]" and "(Smith et al., 2020)" are signposts for people who
 * want to look a source up; for everyone else they interrupt the sentence, and
 * a screen reader reads each one out. So the reader treats them as quiet,
 * optional links: each opens its reference on request, and a reading
 * preference can hide them altogether. The text itself is never changed, so
 * highlights and search still line up character for character.
 *
 * Numbered citations are only recognized when every number is in the
 * reference list, so "[0, 1]" in a formula is left alone. Author-year
 * citations are only recognized inside parentheses, where they can be hidden
 * without breaking the sentence ("as Smith (2020) showed" is left as written).
 */

import type { IRNode, SemanticDocument } from "./ir";

export type Reference = {
  key: string;
  /** What the paper prints, e.g. "12"; null for author-year lists. */
  label: string | null;
  text: string;
  links: { href: string; label: string }[];
  /** The reference list node it belongs to. */
  nodeId: string;
  surname: string | null;
  year: string | null;
};

export type ReferenceIndex = {
  byNumber: Map<number, string>;
  byAuthorYear: Map<string, string>;
  byKey: Map<string, Reference>;
};

export type Citation = {
  /** Where the citation's own text starts and ends (the brackets included). */
  start: number;
  end: number;
  /** Where the hideable part starts: the space before the citation, if any. */
  hideFrom: number;
  keys: string[];
  /** What a screen reader says, e.g. "References 3 to 5". */
  label: string;
};

const LEADING_LABEL = /^\s*(?:\[(\d{1,3})\]|(\d{1,3})\.)\s+/;
const YEAR = /\b((?:19|20)\d{2})[a-z]?\b/;
const DOI = /\b(10\.\d{4,9}\/[^\s"<>]*[^\s"<>.,;:)\]])/i;
const ARXIV = /arXiv:\s?(\d{4}\.\d{4,5})(v\d+)?/i;
const URL_RE = /\bhttps?:\/\/[^\s"<>]*[^\s"<>.,;:)\]]/i;

export function parseReferences(ir: SemanticDocument): Reference[] {
  const lists = ir.nodes.filter(
    (n): n is Extract<IRNode, { type: "list" }> => n.type === "list" && n.role === "references",
  );
  const out: Reference[] = [];
  for (const list of lists) {
    for (const raw of list.items) {
      const match = LEADING_LABEL.exec(raw);
      const label = match ? (match[1] ?? match[2]) : null;
      const text = match ? raw.slice(match[0].length).trim() : raw.trim();
      const index = out.length + 1;
      out.push({
        key: label ? `ref-${label}` : `ref-i${index}`,
        label,
        text,
        links: linksIn(text),
        nodeId: list.id,
        surname: firstSurname(text),
        year: YEAR.exec(text)?.[1] ?? null,
      });
    }
  }
  // Keys must be unique even if a paper repeats a label.
  const seen = new Set<string>();
  for (const [i, ref] of out.entries()) {
    if (seen.has(ref.key)) ref.key = `${ref.key}-${i}`;
    seen.add(ref.key);
  }
  return out;
}

function linksIn(text: string): Reference["links"] {
  const links: Reference["links"] = [];
  const doi = DOI.exec(text)?.[1];
  if (doi) links.push({ href: `https://doi.org/${doi}`, label: "DOI" });
  const arxiv = ARXIV.exec(text)?.[1];
  if (arxiv) links.push({ href: `https://arxiv.org/abs/${arxiv}`, label: "arXiv" });
  const url = URL_RE.exec(text)?.[0];
  if (url && !links.some((l) => url.includes(l.href.split("//")[1]))) {
    links.push({ href: url, label: "Link" });
  }
  return links;
}

/** "Z. Xu, K. Wu, ..." -> "Xu"; "Smith, J., & Doe, A. (2020)" -> "Smith". */
function firstSurname(text: string): string | null {
  const firstAuthor = text.split(/,|\band\b|&/)[0] ?? "";
  const words = firstAuthor
    .split(/\s+/)
    .filter((w) => /^\p{Lu}/u.test(w) && !/^\p{Lu}\.(-?\p{Lu}\.)*$/u.test(w));
  return words.at(-1)?.replace(/[^\p{L}'’-]/gu, "") || null;
}

export function indexReferences(refs: Reference[]): ReferenceIndex {
  const byNumber = new Map<number, string>();
  const byAuthorYear = new Map<string, string>();
  const byKey = new Map<string, Reference>();
  for (const ref of refs) {
    byKey.set(ref.key, ref);
    if (ref.label) byNumber.set(Number(ref.label), ref.key);
    if (ref.surname && ref.year) {
      const k = `${ref.surname.toLowerCase()}|${ref.year}`;
      if (!byAuthorYear.has(k)) byAuthorYear.set(k, ref.key);
    }
  }
  return { byNumber, byAuthorYear, byKey };
}

const NUMERIC = /\[(\d{1,3}(?:\s*[–-]\s*\d{1,3})?(?:\s*,\s*\d{1,3}(?:\s*[–-]\s*\d{1,3})?)*)\]/g;
const PARENTHETICAL = /\(([^()]{4,240})\)/g;
const AUTHOR_YEAR = /^\s*(?:see\s+|e\.g\.,?\s+|cf\.\s+)?(\p{Lu}[\p{L}'’-]+)[^;]*?,?\s((?:19|20)\d{2})[a-z]?\s*$/u;

export function findCitations(text: string, index: ReferenceIndex): Citation[] {
  if (index.byKey.size === 0) return [];
  const found: Citation[] = [];

  if (index.byNumber.size > 0) {
    for (const m of text.matchAll(NUMERIC)) {
      const numbers = expand(m[1]);
      if (numbers.length === 0 || numbers.some((n) => !index.byNumber.has(n))) continue;
      const start = m.index;
      found.push({
        start,
        end: start + m[0].length,
        hideFrom: start > 0 && text[start - 1] === " " ? start - 1 : start,
        keys: numbers.map((n) => index.byNumber.get(n) as string),
        label: numericLabel(numbers),
      });
    }
  }

  if (index.byAuthorYear.size > 0) {
    for (const m of text.matchAll(PARENTHETICAL)) {
      const parts = m[1].split(";");
      const keys: string[] = [];
      const names: string[] = [];
      for (const part of parts) {
        const cite = AUTHOR_YEAR.exec(part);
        const key = cite && index.byAuthorYear.get(`${cite[1].toLowerCase()}|${cite[2]}`);
        if (key) {
          keys.push(key);
          names.push(`${cite[1]} ${cite[2]}`);
        }
      }
      // Every part must be a citation, or the parenthesis says something else too.
      if (keys.length === 0 || keys.length !== parts.length) continue;
      const start = m.index;
      found.push({
        start,
        end: start + m[0].length,
        hideFrom: start > 0 && text[start - 1] === " " ? start - 1 : start,
        keys,
        label: `${keys.length === 1 ? "Reference" : "References"}: ${names.join("; ")}`,
      });
    }
  }
  return found.sort((a, b) => a.start - b.start);
}

function expand(spec: string): number[] {
  const out: number[] = [];
  for (const part of spec.split(",")) {
    const [a, b] = part.split(/[–-]/).map((x) => Number(x.trim()));
    if (b === undefined) out.push(a);
    else if (b >= a && b - a <= 40) for (let n = a; n <= b; n++) out.push(n);
    else return [];
  }
  return out;
}

function numericLabel(numbers: number[]): string {
  if (numbers.length === 1) return `Reference ${numbers[0]}`;
  const contiguous = numbers.every((n, i) => i === 0 || n === numbers[i - 1] + 1);
  return contiguous
    ? `References ${numbers[0]} to ${numbers.at(-1)}`
    : `References ${numbers.join(", ")}`;
}

/** For each reference, the passages that cite it, in reading order. */
export function citingPassages(ir: SemanticDocument, index: ReferenceIndex): Record<string, string[]> {
  const out: Record<string, string[]> = {};
  for (const node of ir.nodes) {
    if (node.type !== "paragraph") continue;
    for (const c of findCitations(node.text, index)) {
      for (const key of c.keys) {
        const list = (out[key] ??= []);
        if (list.at(-1) !== node.id) list.push(node.id);
      }
    }
  }
  return out;
}
