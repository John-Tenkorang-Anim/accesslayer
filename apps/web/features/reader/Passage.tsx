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

import { Sparkles } from "lucide-react";
import { useEffect, useId, useMemo, useRef, useState } from "react";

import type { Annotation } from "@/lib/api";
import { type Citation, findCitations } from "@/lib/citations";
import type { Mark } from "@/lib/ir";

import { useStudy } from "./StudyContext";

type Segment = {
  from: number;
  text: string;
  annotation: Annotation | null;
  style: Mark["style"] | null;
  citation: Citation | null;
};

/**
 * Split text where highlights, typesetting or citations change; later
 * highlights win where they overlap. None of these change the text itself
 * (marks only change how it looks; citations become buttons around the same
 * characters), so selection offsets stay exact.
 */
export function segment(
  text: string,
  annotations: Annotation[],
  marks: Mark[] = [],
  citations: Citation[] = [],
): Segment[] {
  const highlights = annotations.filter((a) => a.end > a.start);
  if (highlights.length === 0 && marks.length === 0 && citations.length === 0) {
    return [{ from: 0, text, annotation: null, style: null, citation: null }];
  }
  const clamp = (n: number) => Math.max(0, Math.min(text.length, n));
  const cuts = new Set([0, text.length]);
  for (const r of [...highlights, ...marks]) {
    cuts.add(clamp(r.start));
    cuts.add(clamp(r.end));
  }
  for (const c of citations) {
    cuts.add(clamp(c.hideFrom));
    cuts.add(clamp(c.start));
    cuts.add(clamp(c.end));
  }
  const points = [...cuts].sort((x, y) => x - y);
  const out: Segment[] = [];
  for (let i = 0; i < points.length - 1; i++) {
    const [from, to] = [points[i], points[i + 1]];
    if (from === to) continue;
    const covering = highlights.filter((a) => a.start <= from && a.end >= to);
    const mark = marks.find((m) => m.start <= from && m.end >= to);
    out.push({
      from,
      text: text.slice(from, to),
      annotation: covering.at(-1) ?? null,
      style: mark?.style ?? null,
      citation: citations.find((c) => c.hideFrom <= from && c.end >= to) ?? null,
    });
  }
  return out;
}

/** Text, or a citation: a quiet button that opens its reference (hideable in settings). */
function Piece({ seg }: { seg: Segment }) {
  const { setPopover, popover } = useStudy();
  const c = seg.citation;
  if (!c) return <Styled seg={seg} />;
  const isButton = seg.from === c.start;
  const open = popover?.kind === "citation" && popover.keys === c.keys;
  return (
    <span className="cite-wrap">
      {isButton ? (
        <button
          type="button"
          className="cite"
          aria-label={c.label}
          aria-haspopup="dialog"
          aria-expanded={open}
          onClick={(e) =>
            setPopover(open ? null : { kind: "citation", keys: c.keys, label: c.label, anchor: e.currentTarget })
          }
        >
          {seg.text}
        </button>
      ) : (
        seg.text
      )}
    </span>
  );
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
  const { annotations, openPanel, setEditingId, referenceIndex, setPopover } = useStudy();
  const mine = annotations.filter((a) => a.node_id === nodeId);
  const citations = useMemo(() => findCitations(text, referenceIndex), [text, referenceIndex]);
  const segments = segment(text, mine, marks, citations);

  return (
    <div className={`passage ${className ?? ""}`}>
      <Tag id={nodeId} data-passage={nodeId} className="passage-text">
        {segments.map((seg, i) => {
          if (!seg.annotation) return <Piece key={i} seg={seg} />;
          const a = seg.annotation;
          const isLast = !segments.slice(i + 1).some((s) => s.annotation?.id === a.id);
          return (
            <span key={i}>
              <mark
                className={`hl hl-${a.color}`}
                data-annotation={a.id}
                title="Highlight: click to change or remove"
                onClick={(e) => {
                  // A click that ends a text selection is for the selection toolbar.
                  if (!window.getSelection()?.isCollapsed) return;
                  setPopover({ kind: "highlight", id: a.id, anchor: e.currentTarget });
                }}
              >
                <Piece seg={seg} />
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
      <PassageMenu nodeId={nodeId} text={text} highlights={mine.filter((a) => a.end > a.start)} />
    </div>
  );
}

function PassageMenu({
  nodeId,
  text,
  highlights,
}: {
  nodeId: string;
  text: string;
  highlights: Annotation[];
}) {
  const {
    aiAvailable,
    explain,
    highlight,
    openPanel,
    setAskFocus,
    setEditingId,
    announce,
    removeHighlights,
    draftCard,
  } = useStudy();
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
        openPanel("ai");
      },
    },
    {
      label: "Highlight",
      run: () => {
        close();
        void highlight({ nodeId, start: 0, end: text.length, quote: text });
      },
    },
    ...(highlights.length > 0
      ? [
          {
            label: highlights.length === 1 ? "Remove highlight" : `Remove ${highlights.length} highlights`,
            run: () => {
              close();
              void removeHighlights(highlights.map((h) => h.id));
            },
          },
        ]
      : []),
    { label: "Add a note", run: () => void addNote() },
    {
      label: "Make a practice card",
      run: () => {
        close(false);
        draftCard({ answer: text, nodeId });
      },
    },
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
                  className={action.ai ? "ai-action" : undefined}
                  onClick={action.run}
                >
                  {action.ai && <Sparkles size={14} aria-hidden="true" />}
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
