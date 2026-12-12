/**
 * Talking to the AccessLayer API.
 *
 * The browser calls it through this site, at /api (next.config.ts forwards
 * those requests to API_URL), so the sign-in cookie goes with every request
 * and every image. Server components call API_URL directly, passing the
 * cookie along: see serverApi.ts.
 */

import type { SourceRef } from "./ir";
import { signInHref } from "./session";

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
  allow_signup: boolean;
};

export const PUBLIC_API_URL = "/api";

export type Account = { email: string; created_at: string };

/** An error whose message is a sentence we can show to people as-is. */
export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}

export async function request<T>(path: string, init?: RequestInit, base = PUBLIC_API_URL): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${base}${path}`, { cache: "no-store", ...init });
  } catch {
    throw new ApiError(
      "AccessLayer's server can't be reached. Check that the API is running, then try again.",
      0,
    );
  }
  if (response.status === 401 && typeof window !== "undefined" && !path.startsWith("/auth/")) {
    // The sign-in ended (expired, or signed out in another tab).
    window.location.assign(signInHref(window.location.pathname + window.location.search));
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

// --- Browser-side (client components) ---------------------------------------------------

function json(method: string, body: unknown): RequestInit {
  return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

export const account = {
  signUp: (email: string, password: string) =>
    request<Account>("/auth/signup", json("POST", { email, password })),
  signIn: (email: string, password: string) =>
    request<Account>("/auth/login", json("POST", { email, password })),
  signOut: () => request<void>("/auth/logout", { method: "POST" }),
  me: () => request<Account>("/auth/me"),
};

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
  /** Figures matching what someone remembers about them, across their documents. */
  findFigures: (query: string) =>
    request<{ matches: { document_id: string; figure_id: string; why: string }[]; model: string }>(
      "/figures/find",
      json("POST", { query }),
    ),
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
  const url = `${PUBLIC_API_URL}/documents/${documentId}/pages/${page}/image`;
  if (!source) return url;
  const query = new URLSearchParams(Object.entries(source.bbox).map(([k, v]) => [k, String(v)]));
  return `${url}?${query}`;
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
