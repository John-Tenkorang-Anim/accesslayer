/**
 * Talking to the AccessLayer API.
 *
 * Server components call the API directly (API_URL). The browser calls it at
 * NEXT_PUBLIC_API_URL; images of original pages are loaded from there too.
 */

import type { SemanticDocument, SourceRef } from "./ir";

export type JobState =
  | "QUEUED"
  | "PARSING"
  | "OCR"
  | "LAYOUT"
  | "SEMANTIC_PROCESSING"
  | "VALIDATING"
  | "READY"
  | "FAILED";

export type Stage = {
  key: string;
  label: string;
  state: "pending" | "current" | "done" | "skipped" | "stopped";
};

export type DocumentSummary = {
  id: string;
  filename: string;
  title: string | null;
  status: JobState;
  page_count: number | null;
  ai_enabled: boolean;
  created_at: string;
};

export type DocumentDetail = DocumentSummary & {
  stages: Stage[];
  error: { code: string; message: string; retryable: boolean; will_retry: boolean } | null;
  attempts: number;
};

export type ServerConfig = {
  ai_available: boolean;
  ai_provider: string | null;
  web_search: boolean;
  max_upload_mb: number;
  max_pages: number;
};

export const PUBLIC_API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const SERVER_API_URL = process.env.API_URL ?? PUBLIC_API_URL;

/** An error whose message is a sentence we can show to people as-is. */
export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit, base = PUBLIC_API_URL): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${base}${path}`, { cache: "no-store", ...init });
  } catch {
    throw new ApiError(
      "AccessLayer's server can't be reached. Check that the API is running, then try again.",
      0,
    );
  }
  if (!response.ok) {
    let message = "Something went wrong. Please try again.";
    try {
      const body = await response.json();
      if (typeof body.detail === "string") message = body.detail;
    } catch {
      /* keep the generic message */
    }
    throw new ApiError(message, response.status);
  }
  return response.status === 204 ? (undefined as T) : ((await response.json()) as T);
}

// --- Server-side (server components) -------------------------------------------------

export const server = {
  config: () => request<ServerConfig>("/config", undefined, SERVER_API_URL),
  documents: () => request<DocumentSummary[]>("/documents", undefined, SERVER_API_URL),
  document: (id: string) =>
    request<DocumentDetail>(`/documents/${encodeURIComponent(id)}`, undefined, SERVER_API_URL),
  semantic: (id: string) =>
    request<SemanticDocument>(
      `/documents/${encodeURIComponent(id)}/semantic`,
      undefined,
      SERVER_API_URL,
    ),
  /** How a figure is served: "image/svg+xml" for drawings, an image type for pictures. */
  figureType: async (id: string, nodeId: string): Promise<string | null> => {
    try {
      const res = await fetch(
        `${SERVER_API_URL}/documents/${encodeURIComponent(id)}/figures/${encodeURIComponent(nodeId)}`,
        { cache: "no-store" },
      );
      await res.body?.cancel();
      return res.ok ? (res.headers.get("content-type") ?? null) : null;
    } catch {
      return null;
    }
  },
  annotations: (id: string) =>
    request<Annotation[]>(
      `/documents/${encodeURIComponent(id)}/annotations`,
      undefined,
      SERVER_API_URL,
    ),
};

// --- Browser-side (client components) ---------------------------------------------------

export const browser = {
  upload: (file: File, useAi: boolean) => {
    const form = new FormData();
    form.append("file", file);
    form.append("use_ai", String(useAi));
    return request<DocumentDetail>("/documents", { method: "POST", body: form });
  },
  document: (id: string) => request<DocumentDetail>(`/documents/${encodeURIComponent(id)}`),
  /** Add the bundled sample paper (a generated example, labeled as one). */
  example: () => request<DocumentDetail>("/documents/example", { method: "POST" }),
  retry: (id: string) =>
    request<DocumentDetail>(`/documents/${encodeURIComponent(id)}/retry`, { method: "POST" }),
  remove: (id: string) =>
    request<void>(`/documents/${encodeURIComponent(id)}`, { method: "DELETE" }),
  feedback: (id: string, body: FeedbackBody) =>
    request<{ message: string }>(`/documents/${encodeURIComponent(id)}/feedback`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
};

const json = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});
const docPath = (id: string) => `/documents/${encodeURIComponent(id)}`;

/** The reader's own layer: highlights, notes, and AI help on demand. */
export const study = {
  createAnnotation: (id: string, body: NewAnnotation) =>
    request<Annotation>(`${docPath(id)}/annotations`, json("POST", body)),
  updateAnnotation: (id: string, annotationId: string, body: { note?: string | null; color?: HighlightColor }) =>
    request<Annotation>(`${docPath(id)}/annotations/${annotationId}`, json("PATCH", body)),
  deleteAnnotation: (id: string, annotationId: string) =>
    request<void>(`${docPath(id)}/annotations/${annotationId}`, { method: "DELETE" }),
  explain: (id: string, body: { level: ReadingLevel; node_id?: string; quote?: string }) =>
    request<StudyResult<Explanation>>(`${docPath(id)}/explain`, json("POST", body)),
  ask: (id: string, body: AskBody) =>
    request<StudyResult<Answer>>(`${docPath(id)}/ask`, json("POST", body)),
  practice: (
    id: string,
    body: { node_id?: string; level: ReadingLevel; count?: number; avoid?: string[] },
  ) => request<StudyResult<PracticeSet>>(`${docPath(id)}/practice`, json("POST", body)),
};

export type PracticeSet = {
  questions: { question: string; answer: string; passage_id: string }[];
};

// --- Connecting an AI model (Settings) -------------------------------------------------

export type AIConnection = {
  connected: boolean;
  source: "app" | "environment" | null;
  provider: string | null;
  model: string | null;
  model_label: string | null;
  key_hint: string | null;
  models: Record<string, string>;
  can_change: boolean;
  needs_admin_token: boolean;
};

const adminHeaders = (token?: string): Record<string, string> =>
  token ? { "X-AccessLayer-Admin": token } : {};

export const aiSettings = {
  get: (token?: string) =>
    request<AIConnection>("/settings/ai", { headers: adminHeaders(token) }),
  connect: (body: { api_key: string; model: string }, token?: string) =>
    request<AIConnection>("/settings/ai", {
      method: "POST",
      headers: { "Content-Type": "application/json", ...adminHeaders(token) },
      body: JSON.stringify(body),
    }),
  disconnect: (token?: string) =>
    request<AIConnection>("/settings/ai", { method: "DELETE", headers: adminHeaders(token) }),
};

export type HighlightColor = "yellow" | "green" | "blue" | "pink" | "purple";
export type Annotation = {
  id: string;
  node_id: string;
  start: number;
  end: number;
  quote: string;
  color: HighlightColor;
  note: string | null;
  created_at: string;
};
export type NewAnnotation = Omit<Annotation, "id" | "created_at" | "note" | "color"> & {
  color?: HighlightColor;
  note?: string;
};

export type ReadingLevel = "grade1" | "grade5" | "high_school" | "university";
export const READING_LEVELS: { value: ReadingLevel; label: string; hint: string }[] = [
  { value: "grade1", label: "Grade 1", hint: "Like you’re 6" },
  { value: "grade5", label: "Grade 5", hint: "Like you’re 10" },
  { value: "high_school", label: "High school", hint: "Clear, few terms" },
  { value: "university", label: "University", hint: "Terms explained" },
];

export type StudyResult<T> = {
  output: T;
  model: string;
  prompt_version: string;
  prediction_id: string;
};
export type Explanation = {
  explanation: string;
  key_terms: { term: string; meaning: string }[];
};
export type Answer = { text: string; sources: { title: string; url: string }[] };
export type AskBody = {
  question: string;
  level: ReadingLevel;
  node_id?: string;
  quote?: string;
  web_search: boolean;
  history: { role: "user" | "assistant"; text: string }[];
};

export type FeedbackBody = {
  node_id: string;
  rating: "useful" | "partially" | "not_useful";
  problems: string[];
  comment?: string;
};

// --- Links to the original document ---------------------------------------------------

export function originalPdfUrl(documentId: string): string {
  return `${PUBLIC_API_URL}/documents/${documentId}/original`;
}

/** The figure itself: SVG for drawings, the original file for pictures. */
export function figureUrl(documentId: string, nodeId: string): string {
  return `${PUBLIC_API_URL}/documents/${documentId}/figures/${nodeId}`;
}

/** URL of a rendered image of a page, or of one region of it. */
export function pageImageUrl(documentId: string, page: number, source?: SourceRef): string {
  const url = new URL(`${PUBLIC_API_URL}/documents/${documentId}/pages/${page}/image`);
  if (source) {
    for (const [key, value] of Object.entries(source.bbox)) url.searchParams.set(key, String(value));
  }
  return url.toString();
}

/** In-app page that shows an original page, optionally highlighting a region. */
export function sourcePageHref(documentId: string, source: SourceRef): string {
  const { x0, y0, x1, y1 } = source.bbox;
  return `/documents/${documentId}/pages/${source.page}?x0=${x0}&y0=${y0}&x1=${x1}&y1=${y1}`;
}

export const STATUS_TEXT: Record<JobState, string> = {
  QUEUED: "Waiting to start",
  PARSING: "Converting",
  OCR: "Converting",
  LAYOUT: "Converting",
  SEMANTIC_PROCESSING: "Converting",
  VALIDATING: "Converting",
  READY: "Ready to read",
  FAILED: "Could not be converted",
};
