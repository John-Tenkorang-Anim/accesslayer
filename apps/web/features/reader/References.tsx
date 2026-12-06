"use client";

/**
 * References, kept out of the way until someone wants them.
 *
 * The list at the end of the paper starts folded: one line says how many
 * sources there are, and a button shows them. Each entry shows its title
 * plainly, links to its DOI or arXiv page when the paper gives one, and links
 * back to every passage that cites it. Citations in the text ("[12]") are
 * quiet buttons that open the reference where you are reading; a reading
 * preference can hide them altogether.
 */

import { ArrowUpLeft, ExternalLink } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import type { Reference } from "@/lib/citations";

import { useStudy } from "./StudyContext";

export const SHOW_REFERENCE = "accesslayer:show-reference";

/** Open the reference list and move to one entry. */
export function showReference(key: string) {
  window.dispatchEvent(new CustomEvent(SHOW_REFERENCE, { detail: key }));
}

export function ReferenceList({ nodeId }: { nodeId: string }) {
  const { references, citedIn } = useStudy();
  const mine = references.filter((r) => r.nodeId === nodeId);
  const [open, setOpen] = useState(false);
  const [target, setTarget] = useState<string | null>(null);

  const reveal = useCallback(
    (key: string) => {
      if (!mine.some((r) => r.key === key)) return;
      setOpen(true);
      setTarget(key);
    },
    [mine],
  );

  useEffect(() => {
    const onShow = (e: Event) => reveal((e as CustomEvent<string>).detail);
    const onHash = () => {
      const key = decodeURIComponent(window.location.hash.slice(1));
      if (key.startsWith("ref-")) reveal(key);
    };
    onHash();
    window.addEventListener(SHOW_REFERENCE, onShow);
    window.addEventListener("hashchange", onHash);
    return () => {
      window.removeEventListener(SHOW_REFERENCE, onShow);
      window.removeEventListener("hashchange", onHash);
    };
  }, [reveal]);

  // After the list opens, bring the chosen entry into view and focus it.
  useEffect(() => {
    if (!open || !target) return;
    const el = document.getElementById(target);
    el?.scrollIntoView({ block: "center" });
    el?.focus({ preventScroll: true });
    setTarget(null);
  }, [open, target]);

  if (mine.length === 0) return null;
  const citedCount = mine.filter((r) => citedIn[r.key]?.length).length;

  return (
    <section id={nodeId} className="reference-list" aria-label="Reference list">
      {/* Native disclosure: opens with or without JavaScript. */}
      <details open={open} onToggle={(e) => setOpen(e.currentTarget.open)}>
        <summary className="reference-head">
          <span className="reference-summary">
            {mine.length} {mine.length === 1 ? "source" : "sources"}
            {citedCount > 0 && <span> · {citedCount} cited in the text</span>}
          </span>
          <span className="reference-toggle" aria-hidden="true">
            {open ? "Hide" : "Show"}
          </span>
        </summary>
        <ol className="references">
          {mine.map((ref, i) => (
            <ReferenceEntry key={ref.key} reference={ref} fallbackLabel={String(i + 1)} />
          ))}
        </ol>
      </details>
    </section>
  );
}

function ReferenceEntry({ reference, fallbackLabel }: { reference: Reference; fallbackLabel: string }) {
  const { citedIn } = useStudy();
  const citing = citedIn[reference.key] ?? [];
  return (
    <li id={reference.key} tabIndex={-1}>
      <span className="ref-label" aria-hidden="true">
        {reference.label ?? fallbackLabel}
      </span>
      <div className="ref-body">
        <ReferenceText text={reference.text} />
        {(reference.links.length > 0 || citing.length > 0) && (
          <p className="ref-meta">
            {reference.links.map((l) => (
              <a key={l.href} href={l.href} target="_blank" rel="noreferrer" className="ref-link">
                {l.label}
                <ExternalLink size={12} aria-hidden="true" />
                <span className="visually-hidden"> (opens in a new tab)</span>
              </a>
            ))}
            {citing.length > 0 && (
              <span className="ref-cited">
                {citing.length === 1 ? (
                  <a href={`#${citing[0]}`} aria-label="Back to where it’s cited">
                    <ArrowUpLeft size={12} aria-hidden="true" />
                    Back
                  </a>
                ) : (
                  <>
                    <span>Cited in</span>
                    {citing.map((id, i) => (
                      <a
                        key={id}
                        href={`#${id}`}
                        aria-label={`Back to citation ${i + 1} of ${citing.length}`}
                      >
                        {i + 1}
                      </a>
                    ))}
                  </>
                )}
              </span>
            )}
          </p>
        )}
      </div>
    </li>
  );
}

/** Authors, then the title (between quotation marks in most styles) set apart. */
export function ReferenceText({ text }: { text: string }) {
  const m = /^(.*?)[“"](.+?)[,.]?[”"](.*)$/s.exec(text);
  if (!m) return <p className="ref-text">{text}</p>;
  return (
    <p className="ref-text">
      <span className="ref-authors">{m[1].replace(/[,\s]+$/, "")}</span>{" "}
      <span className="ref-title">{m[2]}</span>
      <span className="ref-rest">{m[3].replace(/^[,.\s]+/, " ")}</span>
    </p>
  );
}
