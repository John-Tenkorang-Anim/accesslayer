/**
 * People's own edits to a document's code listings, kept in this browser.
 *
 * The document is never changed: an edit is a copy, stored per document and
 * listing, until the person restores the original. Components subscribe, so a
 * listing can run the edited code of the listings above it.
 */

import { useSyncExternalStore } from "react";

type Edits = Record<string, string>;

const listeners = new Set<() => void>();
const cache = new Map<string, Edits>();

const key = (documentId: string) => `accesslayer-code-${documentId}`;

export function codeEdits(documentId: string): Edits {
  let edits = cache.get(documentId);
  if (!edits) {
    try {
      edits = JSON.parse(localStorage.getItem(key(documentId)) ?? "{}") as Edits;
    } catch {
      edits = {};
    }
    cache.set(documentId, edits);
  }
  return edits;
}

export function setCodeEdit(documentId: string, nodeId: string, text: string | null) {
  const next = { ...codeEdits(documentId) };
  if (text === null) delete next[nodeId];
  else next[nodeId] = text;
  cache.set(documentId, next);
  try {
    localStorage.setItem(key(documentId), JSON.stringify(next));
  } catch {
    // Storage full or blocked: the edit still lives for this visit.
  }
  listeners.forEach((l) => l());
}

const EMPTY: Edits = {};

/** The edits for a document; re-renders when any of them changes. */
export function useCodeEdits(documentId: string): Edits {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => codeEdits(documentId),
    () => EMPTY,
  );
}
