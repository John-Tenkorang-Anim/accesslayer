"use client";

import { useEffect, useRef } from "react";

/**
 * A <details> that starts open on wide screens and closed on narrow ones, so
 * on a phone the document text is not pushed below a long contents list.
 * Without JavaScript it simply stays open.
 */
export function CollapseOnSmallScreens({
  summary,
  children,
}: {
  summary: string;
  children: React.ReactNode;
}) {
  const ref = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    if (ref.current && window.matchMedia("(max-width: 63.99rem)").matches) {
      ref.current.open = false;
    }
  }, []);
  return (
    <details ref={ref} open className="toc-sections">
      <summary>{summary}</summary>
      {children}
    </details>
  );
}
