/**
 * TypeScript mirror of the Semantic IR (services/api/accesslayer/ir/schema.py).
 * The Python models are the source of truth; change both together, and update
 * docs/architecture/semantic-ir.md.
 */

export type BBox = { x0: number; y0: number; x1: number; y1: number };
export type SourceRef = { page: number; bbox: BBox };
export type Origin = "text_layer" | "ocr" | "inferred";

/** Content written by an AI model. Always presented to users as AI-written. */
export type GeneratedText = {
  text: string;
  detail: string | null;
  uncertain: string[];
  model: string;
  prompt_version: string;
  prediction_id: string;
};

type Base = { id: string; source: SourceRef[]; confidence: number; origin: Origin };

export type HeadingNode = Base & {
  type: "heading";
  level: number;
  text: string;
  number: string | null;
};
/** A styled range of a paragraph's text: a subscript, superscript or math variable. */
export type Mark = { start: number; end: number; style: "sub" | "sup" | "var" };
export type ParagraphNode = Base & {
  type: "paragraph";
  text: string;
  role: "body" | "abstract" | "authors";
  marks?: Mark[];
};
export type ListNode = Base & {
  type: "list";
  ordered: boolean;
  role: "body" | "references";
  items: string[];
};
export type FigureNode = Base & {
  type: "figure";
  number: string | null;
  caption: string | null;
  region_detected: boolean;
  labels: string[];
  description: GeneratedText | null;
};
export type TableNode = Base & {
  type: "table";
  number: string | null;
  caption: string | null;
  structure_detected: boolean;
  header: string[];
  rows: string[][];
};
export type EquationNode = Base & {
  type: "equation";
  number: string | null;
  text: string;
  spoken: string;
  /** The equation rebuilt from the page layout, as MathML (no AI involved). */
  mathml?: string | null;
  /** The same as LaTeX, for copying. */
  tex?: string | null;
  latex: GeneratedText | null;
  explanation: GeneratedText | null;
  symbols: { symbol: string; meaning: string }[];
};
export type FootnoteNode = Base & { type: "footnote"; marker: string | null; text: string };
export type PageMarkerNode = Base & { type: "page_marker"; page: number };
export type NoticeNode = Base & {
  type: "notice";
  severity: "info" | "warning";
  text: string;
};

export type IRNode =
  | HeadingNode
  | ParagraphNode
  | ListNode
  | FigureNode
  | TableNode
  | EquationNode
  | FootnoteNode
  | PageMarkerNode
  | NoticeNode;

export type Issue = {
  code: string;
  severity: "info" | "warning" | "error";
  message: string;
  node_id: string | null;
  page: number | null;
};

export type SemanticDocument = {
  schema_version: string;
  document_id: string;
  title: string;
  language: string;
  page_count: number;
  source_kind: "native" | "scanned" | "mixed";
  page_sizes: [number, number][];
  nodes: IRNode[];
  issues: Issue[];
  pipeline_version: string;
};
