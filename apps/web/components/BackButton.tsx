"use client";

/**
 * A plain back arrow: returns to the page you came from, like the browser's
 * own Back. Opened in a fresh tab, with nothing to go back to, it goes to
 * `fallback` instead.
 */

import { ArrowLeft } from "lucide-react";
import { useRouter } from "next/navigation";

export function BackButton({ fallback = "/workspace" }: { fallback?: string }) {
  const router = useRouter();
  return (
    <button
      type="button"
      className="icon-button back-button"
      aria-label="Back"
      title="Back"
      onClick={() => (window.history.length > 1 ? router.back() : router.push(fallback))}
    >
      <ArrowLeft size={18} aria-hidden="true" />
    </button>
  );
}
