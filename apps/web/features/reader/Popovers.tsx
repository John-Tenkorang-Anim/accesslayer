"use client";

/**
 * Small panels that open beside what you clicked:
 *
 * - a citation: the reference(s) it points to, without leaving the sentence;
 * - a highlight: change its color, add a note, make a practice card, or
 *   remove it.
 *
 * Each is a non-modal dialog. Focus moves into it; Escape, a click outside or
 * the close button closes it and returns focus to where you were.
 */

import { X } from "lucide-react";
import { useEffect, useLayoutEffect, useRef, useState } from "react";

import type { HighlightColor } from "@/lib/api";

import { ReferenceText, showReference } from "./References";
import { useStudy } from "./StudyContext";

const COLORS: HighlightColor[] = ["yellow", "green", "blue", "pink", "purple"];
const MAX_SHOWN = 6;

export function ReaderPopovers() {
  const { popover, setPopover } = useStudy();
  const ref = useRef<HTMLDivElement>(null);
  // Start off-screen (not hidden), so focus can move in before it is placed.
  const [position, setPosition] = useState<React.CSSProperties>({ left: -9999, top: 0 });

  const anchor = popover?.anchor ?? null;

  // Sit under the anchor (or above it near the bottom of the window), and follow it on scroll.
  useLayoutEffect(() => {
    if (!anchor) return;
    const place = () => {
      const a = anchor.getBoundingClientRect();
      const panel = ref.current?.getBoundingClientRect();
      const width = panel?.width ?? 320;
      const height = panel?.height ?? 200;
      const left = Math.min(Math.max(8, a.left + a.width / 2 - width / 2), window.innerWidth - width - 8);
      const below = a.bottom + 8 + height < window.innerHeight || a.top < height + 16;
      setPosition({ left, top: below ? a.bottom + 8 : a.top - height - 8 });
    };
    place();
    window.addEventListener("scroll", place, true);
    window.addEventListener("resize", place);
    return () => {
      window.removeEventListener("scroll", place, true);
      window.removeEventListener("resize", place);
    };
  }, [anchor, popover]);

  useEffect(() => {
    if (!anchor) return;
    ref.current?.querySelector<HTMLElement>("[data-autofocus]")?.focus({ preventScroll: true });
    const onDown = (e: PointerEvent) => {
      const t = e.target as Node;
      if (!ref.current?.contains(t) && !anchor.contains(t)) setPopover(null);
    };
    // Escape closes it from anywhere, and focus goes back to what opened it.
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      setPopover(null);
      if (anchor.isConnected) anchor.focus({ preventScroll: true });
    };
    document.addEventListener("pointerdown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [anchor, setPopover]);

  if (!popover) return null;

  const close = (returnFocus = true) => {
    setPopover(null);
    if (returnFocus && popover.anchor.isConnected) popover.anchor.focus({ preventScroll: true });
  };

  return (
    <div
      ref={ref}
      className="reader-popover"
      role="dialog"
      aria-label={popover.kind === "citation" ? popover.label : "Highlight"}
      style={position}
    >
      <button type="button" className="icon-button popover-close" aria-label="Close" onClick={() => close()}>
        <X size={16} aria-hidden="true" />
      </button>
      {popover.kind === "citation" ? (
        <CitationContent keys={popover.keys} label={popover.label} close={close} />
      ) : (
        <HighlightContent id={popover.id} close={close} />
      )}
    </div>
  );
}

function CitationContent({
  keys,
  label,
  close,
}: {
  keys: string[];
  label: string;
  close: (returnFocus?: boolean) => void;
}) {
  const { referenceIndex } = useStudy();
  const refs = keys.map((k) => referenceIndex.byKey.get(k)).filter((r) => r !== undefined);
  const shown = refs.slice(0, MAX_SHOWN);
  return (
    <>
      <p className="popover-title" tabIndex={-1} data-autofocus>
        {label}
      </p>
      <ol className="popover-refs">
        {shown.map((r) => (
          <li key={r.key}>
            {r.label && <span className="ref-label">{r.label}</span>}
            <div>
              <ReferenceText text={r.text} />
              <p className="ref-meta">
                {r.links.map((l) => (
                  <a key={l.href} href={l.href} target="_blank" rel="noreferrer" className="ref-link">
                    {l.label}
                    <span className="visually-hidden"> (opens in a new tab)</span>
                  </a>
                ))}
                <button
                  type="button"
                  className="link-button"
                  onClick={() => {
                    close(false);
                    showReference(r.key);
                  }}
                >
                  Show in the reference list
                </button>
              </p>
            </div>
          </li>
        ))}
      </ol>
      {refs.length > shown.length && (
        <p className="hint">And {refs.length - shown.length} more in the reference list.</p>
      )}
    </>
  );
}

function HighlightContent({ id, close }: { id: string; close: (returnFocus?: boolean) => void }) {
  const { annotations, recolor, removeHighlights, setEditingId, openPanel, draftCard } = useStudy();
  const a = annotations.find((x) => x.id === id);
  if (!a) return null;
  return (
    <>
      <p className="popover-title" tabIndex={-1} data-autofocus>
        Highlight
      </p>
      <div className="swatches" role="group" aria-label="Color">
        {COLORS.map((c) => (
          <button
            key={c}
            type="button"
            className={`swatch hl-${c}`}
            aria-label={`${c}${a.color === c ? " (current)" : ""}`}
            aria-pressed={a.color === c}
            onClick={() => void recolor(a.id, c)}
          />
        ))}
      </div>
      {a.note && <p className="popover-note">{a.note}</p>}
      <div className="popover-actions">
        <button
          type="button"
          className="button button-secondary button-small"
          onClick={() => {
            close(false);
            setEditingId(a.id);
            openPanel("notes");
          }}
        >
          {a.note ? "Edit note" : "Add a note"}
        </button>
        <button
          type="button"
          className="button button-secondary button-small"
          onClick={() => {
            close(false);
            draftCard({ answer: a.quote, nodeId: a.node_id });
          }}
        >
          Make a card
        </button>
        <button
          type="button"
          className="button button-danger button-small"
          onClick={() => {
            close(false);
            void removeHighlights([a.id]);
          }}
        >
          {a.note ? "Remove highlight and note" : "Remove highlight"}
        </button>
      </div>
    </>
  );
}
