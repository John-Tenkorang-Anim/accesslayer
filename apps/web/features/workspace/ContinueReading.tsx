"use client";

/**
 * "Continue reading": the document you opened most recently, with how far you
 * got. Both come from this browser (see ReadingProgress); nothing is guessed.
 */

import { ArrowRight, BookOpen } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { type ProgressEntry, readProgress } from "@/features/reader/ReadingProgress";

export function ContinueReading({ available }: { available: string[] }) {
  const [last, setLast] = useState<(ProgressEntry & { id: string }) | null>(null);

  useEffect(() => {
    const entries = Object.entries(readProgress())
      .filter(([id]) => available.includes(id))
      .map(([id, e]) => ({ id, ...e }))
      .sort((a, b) => b.at.localeCompare(a.at));
    setLast(entries[0] ?? null);
  }, [available]);

  if (!last) return null;
  const percent = Math.round(last.progress * 100);
  return (
    <section className="continue card" aria-labelledby="continue-heading">
      <span className="continue-icon" aria-hidden="true">
        <BookOpen size={22} />
      </span>
      <div className="continue-body">
        <h2 id="continue-heading" className="continue-label">
          Continue reading
        </h2>
        <p className="continue-title">{last.title}</p>
        <div className="progress-line" aria-hidden="true">
          <span style={{ width: `${percent}%` }} />
        </div>
        <p className="hint">{percent >= 99 ? "Finished" : `${percent}% read`}</p>
      </div>
      <Link href={`/documents/${last.id}`} className="button">
        Resume
        <span className="visually-hidden"> “{last.title}”</span>
        <ArrowRight size={18} aria-hidden="true" />
      </Link>
    </section>
  );
}

/** "45% read" for one document card, or nothing if it was never opened here. */
export function ProgressNote({ documentId }: { documentId: string }) {
  const [percent, setPercent] = useState<number | null>(null);
  useEffect(() => {
    const entry = readProgress()[documentId];
    setPercent(entry ? Math.round(entry.progress * 100) : null);
  }, [documentId]);
  if (percent === null) return null;
  return (
    <span className="doc-progress">
      <span className="progress-line" aria-hidden="true">
        <span style={{ width: `${percent}%` }} />
      </span>
      {percent >= 99 ? "Finished" : `${percent}% read`}
    </span>
  );
}
