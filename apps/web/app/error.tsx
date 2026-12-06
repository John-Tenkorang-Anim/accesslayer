"use client";

import { useEffect, useRef } from "react";

export default function ErrorPage({ error, reset }: { error: Error; reset: () => void }) {
  const headingRef = useRef<HTMLHeadingElement>(null);
  useEffect(() => headingRef.current?.focus(), []);

  return (
    <main id="main" className="page-main narrow" tabIndex={-1}>
      <h1 ref={headingRef} tabIndex={-1}>
        Something went wrong
      </h1>
      <p>{error.message || "This page could not be loaded."}</p>
      <p className="upload-actions">
        <button type="button" onClick={reset}>
          Try again
        </button>
        <a className="button button-outline" href="/workspace">
          Go to your documents
        </a>
      </p>
    </main>
  );
}
