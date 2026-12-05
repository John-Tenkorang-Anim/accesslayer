"use client";

/**
 * Delete a document after confirmation.
 *
 * After deleting, focus moves somewhere meaningful (the button itself
 * disappears), and the result is announced.
 */

import { useRouter } from "next/navigation";
import { useState } from "react";

import { ApiError, browser } from "@/lib/api";

type Props = {
  documentId: string;
  name: string;
  /** Where to go afterwards. Without it, the current page refreshes. */
  redirectTo?: string;
  /** Element to focus after the page refreshes (e.g. the list heading). */
  focusAfterId?: string;
};

export function DeleteButton({ documentId, name, redirectTo, focusAfterId }: Props) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function onClick() {
    if (busy) return;
    const confirmed = window.confirm(
      `Delete “${name}”? The PDF, the accessible version and any feedback will be removed permanently.`,
    );
    if (!confirmed) return;
    setBusy(true);
    setError("");
    try {
      await browser.remove(documentId);
      announce(`Deleted “${name}”.`);
      if (redirectTo) {
        router.push(redirectTo);
      } else {
        router.refresh();
        if (focusAfterId) document.getElementById(focusAfterId)?.focus();
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "The document could not be deleted.");
      setBusy(false);
    }
  }

  return (
    <span>
      <button
        type="button"
        className="button-danger"
        onClick={onClick}
        aria-disabled={busy}
        aria-label={`Delete “${name}”`}
      >
        {busy ? "Deleting…" : "Delete"}
      </button>
      {error && (
        <span role="alert" className="message message-error">
          {error}
        </span>
      )}
    </span>
  );
}

/** Announce a message through the page-level live region (see app/page.tsx). */
function announce(message: string) {
  const region = document.getElementById("announcer");
  if (region) region.textContent = message;
}
