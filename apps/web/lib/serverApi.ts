/**
 * The API, called from server components on behalf of the person viewing the page.
 *
 * The request carries their sign-in cookie, so the API answers with their
 * documents only. If the sign-in has ended, the page sends them to sign in
 * and back.
 */

import { cookies, headers } from "next/headers";
import { redirect } from "next/navigation";

import {
  type Account,
  type Annotation,
  ApiError,
  type DocumentDetail,
  type DocumentSummary,
  type ServerConfig,
  request,
} from "./api";
import type { SemanticDocument } from "./ir";
import { PATH_HEADER, SESSION_COOKIE, signInHref } from "./session";

const API_URL = (process.env.API_URL ?? "http://localhost:8000").replace(/\/$/, "");

async function signedIn(): Promise<RequestInit> {
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  return token ? { headers: { cookie: `${SESSION_COOKIE}=${token}` } } : {};
}

async function get<T>(path: string): Promise<T> {
  try {
    return await request<T>(path, await signedIn(), API_URL);
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      redirect(signInHref((await headers()).get(PATH_HEADER)));
    }
    throw err;
  }
}

const doc = (id: string) => `/documents/${encodeURIComponent(id)}`;

export const server = {
  /** Who is signed in, or null. Never redirects. */
  me: async (): Promise<Account | null> => {
    try {
      return await request<Account>("/auth/me", await signedIn(), API_URL);
    } catch {
      return null;
    }
  },
  config: () => get<ServerConfig>("/config"),
  documents: () => get<DocumentSummary[]>("/documents"),
  document: (id: string) => get<DocumentDetail>(doc(id)),
  semantic: (id: string) => get<SemanticDocument>(`${doc(id)}/semantic`),
  annotations: (id: string) => get<Annotation[]>(`${doc(id)}/annotations`),
  /** How a figure is served: "image/svg+xml" for drawings, an image type for pictures. */
  figureType: async (id: string, nodeId: string): Promise<string | null> => {
    try {
      // HEAD: only the headers. (Cancelling a GET's body can wait forever in
      // production, where Next keeps a second copy of the response.)
      const res = await fetch(`${API_URL}${doc(id)}/figures/${encodeURIComponent(nodeId)}`, {
        method: "HEAD",
        cache: "no-store",
        ...(await signedIn()),
      });
      return res.ok ? (res.headers.get("content-type") ?? null) : null;
    } catch {
      return null;
    }
  },
};
