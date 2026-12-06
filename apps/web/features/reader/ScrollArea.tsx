"use client";

/**
 * A box that may scroll sideways (a wide equation at large text sizes).
 * Only while its content overflows does it become a labeled, focusable
 * region, so keyboard users can scroll it; otherwise it adds no tab stop.
 */

import { useEffect, useRef, useState } from "react";

export function ScrollArea({
  className,
  label,
  html,
  children,
}: {
  className: string;
  label: string;
  html?: string;
  children?: React.ReactNode;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [overflows, setOverflows] = useState(false);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const check = () => setOverflows(el.scrollWidth > el.clientWidth + 1);
    check();
    const observer = new ResizeObserver(check);
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const a11y = overflows
    ? { tabIndex: 0, role: "region" as const, "aria-label": `${label}, scroll sideways to see all of it` }
    : {};
  return html !== undefined ? (
    <div ref={ref} className={className} {...a11y} dangerouslySetInnerHTML={{ __html: html }} />
  ) : (
    <div ref={ref} className={className} {...a11y}>
      {children}
    </div>
  );
}
