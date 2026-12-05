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
