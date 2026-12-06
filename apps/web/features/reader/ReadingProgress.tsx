"use client";

/**
 * How far you have read, kept in this browser so the workspace can offer
 * "Continue reading" with a real number. Shown as a thin bar at the top of
 * the page (decorative: the percentage is not announced on every scroll).
 */

import { useEffect, useState } from "react";

const KEY = "accesslayer-progress";

export type ProgressEntry = { progress: number; title: string; at: string };

export function readProgress(): Record<string, ProgressEntry> {
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? "{}");
  } catch {
    return {};
  }
}

export function ReadingProgress({ documentId, title }: { documentId: string; title: string }) {
  const [progress, setProgress] = useState(0);

  useEffect(() => {
    let frame = 0;
    let saved = readProgress()[documentId]?.progress ?? 0;
    const measure = () => {
      frame = 0;
      const article = document.querySelector("main article");
      if (!article) return;
      const rect = article.getBoundingClientRect();
      const total = rect.height - window.innerHeight;
      const value = total <= 0 ? 1 : Math.min(1, Math.max(0, -rect.top / total));
      setProgress(value);
      if (value > saved + 0.02 || value === 1) {
        saved = Math.max(saved, value);
        try {
          const all = readProgress();
          all[documentId] = { progress: saved, title, at: new Date().toISOString() };
          localStorage.setItem(KEY, JSON.stringify(all));
        } catch {
          /* private browsing */
        }
      }
    };
    const onScroll = () => {
      if (!frame) frame = requestAnimationFrame(measure);
    };
    // Opening a document counts as reading it, even before scrolling.
    try {
      const all = readProgress();
      all[documentId] = { progress: saved, title, at: new Date().toISOString() };
      localStorage.setItem(KEY, JSON.stringify(all));
    } catch {
      /* private browsing */
    }
    measure();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      window.removeEventListener("scroll", onScroll);
      cancelAnimationFrame(frame);
    };
  }, [documentId, title]);

  return (
    <div className="reading-progress" aria-hidden="true">
      <span style={{ transform: `scaleX(${progress})` }} />
    </div>
  );
}
