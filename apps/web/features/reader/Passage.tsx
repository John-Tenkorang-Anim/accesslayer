"use client";

/**
 * A passage of text the reader can work with.
 *
 * Renders the exact text with the reader's highlights as <mark> elements, and a
 * quiet "More" button in the margin with the things you can do with it:
 * explain it simply, ask about it, highlight it, add a note, copy it.
 *
 * The text node is marked with data-passage so the selection toolbar can map a
 * selection back to character offsets in the original text.
 */

import { useEffect, useId, useRef, useState } from "react";

import type { Annotation } from "@/lib/api";
import type { Mark } from "@/lib/ir";

import { useStudy } from "./StudyContext";

type Segment = { text: string; annotation: Annotation | null; style: Mark["style"] | null };

/**
 * Split text where highlights or typesetting change; later highlights win
 * where they overlap. Marks only change how text looks (subscripts, italic
 * variables), never the text itself, so selection offsets stay exact.
 */
export function segment(text: string, annotations: Annotation[], marks: Mark[] = []): Segment[] {
  if (annotations.length === 0 && marks.length === 0) {
    return [{ text, annotation: null, style: null }];
  }
  const clamp = (n: number) => Math.max(0, Math.min(text.length, n));
  const cuts = new Set([0, text.length]);
  for (const r of [...annotations, ...marks]) {
    cuts.add(clamp(r.start));
    cuts.add(clamp(r.end));
  }
  const points = [...cuts].sort((x, y) => x - y);
  const out: Segment[] = [];
  for (let i = 0; i < points.length - 1; i++) {
    const [from, to] = [points[i], points[i + 1]];
    if (from === to) continue;
    const covering = annotations.filter((a) => a.start <= from && a.end >= to);
    const mark = marks.find((m) => m.start <= from && m.end >= to);
    out.push({
      text: text.slice(from, to),
      annotation: covering.at(-1) ?? null,
      style: mark?.style ?? null,
    });
  }
  return out;
}

function Styled({ seg }: { seg: Segment }) {
  if (seg.style === "sub") return <sub>{seg.text}</sub>;
  if (seg.style === "sup") return <sup>{seg.text}</sup>;
  if (seg.style === "var") return <i className="math-var">{seg.text}</i>;
  return <>{seg.text}</>;
}

export function Passage({
  nodeId,
  text,
  marks,
  as: Tag = "p",
  className,
}: {
  nodeId: string;
  text: string;
  marks?: Mark[];
  as?: "p" | "div";
  className?: string;
}) {
  const { annotations, openPanel, setEditingId } = useStudy();
  const mine = annotations.filter((a) => a.node_id === nodeId);
  const segments = segment(text, mine, marks);

  return (
    <div className={`passage ${className ?? ""}`}>
      <Tag id={nodeId} data-passage={nodeId} className="passage-text">
        {segments.map((seg, i) => {
          if (!seg.annotation) return <Styled key={i} seg={seg} />;
          const a = seg.annotation;
          const isLast = !segments.slice(i + 1).some((s) => s.annotation?.id === a.id);
          return (
            <span key={i}>
              <mark className={`hl hl-${a.color}`} data-annotation={a.id}>
                <Styled seg={seg} />
              </mark>
              {isLast && a.note && (
                <button
                  type="button"
                  className="note-pin"
                  aria-label={`Your note: ${a.note}`}
                  title={a.note}
                  onClick={() => {
                    setEditingId(a.id);
                    openPanel("notes");
                  }}
                >
                  <NoteIcon />
                </button>
              )}
            </span>
          );
        })}
      </Tag>
      <PassageMenu nodeId={nodeId} text={text} />
    </div>
  );
}

function PassageMenu({ nodeId, text }: { nodeId: string; text: string }) {
  const { aiAvailable, explain, highlight, openPanel, setAskFocus, setEditingId, announce } =
    useStudy();
  const [open, setOpen] = useState(false);
  const menuId = useId();
  const buttonRef = useRef<HTMLButtonElement>(null);
  const rootRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: PointerEvent) => {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", onDown);
    return () => document.removeEventListener("pointerdown", onDown);
  }, [open]);

  function close(returnFocus = true) {
    setOpen(false);
    if (returnFocus) buttonRef.current?.focus();
  }

  async function addNote() {
    close(false);
    const created = await highlight({ nodeId, start: 0, end: text.length, quote: text });
    if (created) {
      setEditingId(created.id);
      openPanel("notes");
    }
  }

  const actions: { label: string; run: () => void; ai?: boolean }[] = [
    { label: "Explain simply", ai: true, run: () => (close(false), explain(nodeId)) },
    {
      label: "Ask about this",
      ai: true,
      run: () => {
        close(false);
        setAskFocus({ nodeId, quote: null });
        openPanel("chat");
      },
    },
    {
      label: "Highlight",
      run: () => {
        close();
        void highlight({ nodeId, start: 0, end: text.length, quote: text });
      },
    },
    { label: "Add a note", run: () => void addNote() },
    {
      label: "Copy text",
      run: () => {
        close();
        void navigator.clipboard?.writeText(text).then(() => announce("Copied."));
      },
    },
  ];

  return (
    <div
      ref={rootRef}
      className="passage-menu"
      onKeyDown={(e) => {
        if (e.key === "Escape" && open) {
          e.stopPropagation();
          close();
        }
      }}
    >
      <button
        ref={buttonRef}
        type="button"
        className="icon-button passage-more"
        aria-expanded={open}
        aria-controls={menuId}
        aria-label="Actions for this paragraph"
        onClick={() => setOpen((v) => !v)}
      >
        <MoreIcon />
      </button>
      {open && (
        <ul id={menuId} className="popover-menu">
          {actions
            .filter((a) => !a.ai || aiAvailable)
            .map((action, i) => (
              <li key={action.label}>
                <button
                  type="button"
                  // Move focus into the list so keyboard users land on the first action.
                  autoFocus={i === 0}
                  onClick={action.run}
                >
                  {action.label}
                </button>
              </li>
            ))}
        </ul>
      )}
    </div>
  );
}

export function MoreIcon() {
  return (
    <svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true" focusable="false">
      <circle cx="4.5" cy="10" r="1.6" fill="currentColor" />
      <circle cx="10" cy="10" r="1.6" fill="currentColor" />
      <circle cx="15.5" cy="10" r="1.6" fill="currentColor" />
    </svg>
  );
}

function NoteIcon() {
  return (
    <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true" focusable="false">
      <path
        d="M3 2.5h7.5L13 5v8.5H3z M10.5 2.5V5H13 M5.5 8h5 M5.5 10.5h3.5"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.3"
        strokeLinejoin="round"
      />
    </svg>
  );
}
