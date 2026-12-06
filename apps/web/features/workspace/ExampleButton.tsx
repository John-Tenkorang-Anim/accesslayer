"use client";

/**
 * Opens the bundled sample paper, so the reader can be tried without a file.
 * The sample is a short generated paper, and it is named as a sample.
 */

import { BookOpen } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { ApiError, browser } from "@/lib/api";

export function ExampleButton({
  label = "Explore an example",
  className = "button button-outline",
}: {
  label?: string;
  className?: string;
}) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  return (
    <>
      <button
        type="button"
        className={className}
        aria-disabled={busy}
        onClick={async () => {
          if (busy) return;
          setBusy(true);
          setError("");
          try {
            const doc = await browser.example();
            router.push(`/documents/${doc.id}`);
          } catch (err) {
            setError(err instanceof ApiError ? err.message : "The example could not be opened.");
            setBusy(false);
          }
        }}
      >
        <BookOpen size={18} aria-hidden="true" />
        {busy ? "Opening the example…" : label}
      </button>
      {error && (
        <p className="message message-error" role="alert">
          {error}
        </p>
      )}
    </>
  );
}
