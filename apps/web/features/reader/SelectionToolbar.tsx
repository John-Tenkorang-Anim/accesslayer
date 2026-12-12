"use client";

/**
 * A floating toolbar for selected text: highlight in a color (or remove a
 * highlight the selection touches), add a note, turn it into a practice card,
 * explain simply, ask about it, or copy it.
 *
 * It appears above a selection inside one passage. Keyboard users get the
 * same actions from each paragraph's "More" button, so nothing depends on
 * selecting with a mouse.
 */

import { Sparkles } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

import type { HighlightColor } from "@/lib/api";

import { useStudy } from "./StudyContext";

const COLORS: { value: HighlightColor; label: string }[] = [
  { value: "yellow", label: "Yellow" },
  { value: "green", label: "Green" },
  { value: "blue", label: "Blue" },
  { value: "pink", label: "Pink" },
  { value: "purple", label: "Purple" },
];

type Selected = {
  nodeId: string;
  start: number;
  end: number;
  quote: string;
  top: number;
  left: number;
};

/** Character offset of a point within a passage element. */
function offsetIn(root: HTMLElement, node: Node, offset: number): number {
  const range = document.createRange();
  range.selectNodeContents(root);
  range.setEnd(node, offset);
  return range.toString().length;
}

function passageOf(node: Node | null): HTMLElement | null {
  const el = node instanceof HTMLElement ? node : node?.parentElement;
  return el?.closest<HTMLElement>("[data-passage]") ?? null;
}

export function SelectionToolbar() {
  const {
    aiAvailable,
    highlight,
    explain,
    openPanel,
    setAskFocus,
    setEditingId,
    announce,
    annotations,
    removeHighlights,
    draftCard,
  } = useStudy();
  const [selected, setSelected] = useState<Selected | null>(null);
  const toolbarRef = useRef<HTMLDivElement>(null);

  const read = useCallback(() => {
    const sel = window.getSelection();
    if (!sel || sel.isCollapsed || sel.rangeCount === 0) {
      setSelected(null);
      return;
    }
    const range = sel.getRangeAt(0);
    const root = passageOf(range.startContainer);
    if (!root || root !== passageOf(range.endContainer)) {
      setSelected(null);
      return;
    }
    let start = offsetIn(root, range.startContainer, range.startOffset);
    let end = offsetIn(root, range.endContainer, range.endOffset);
    const full = root.textContent ?? "";
    // Trim spaces the selection picked up at either end.
    while (start < end && /\s/.test(full[start])) start++;
    while (end > start && /\s/.test(full[end - 1])) end--;
    if (end <= start) {
      setSelected(null);
      return;
    }
    const rect = range.getBoundingClientRect();
    setSelected({
      nodeId: root.dataset.passage as string,
      start,
      end,
      quote: full.slice(start, end),
      top: rect.top,
      left: rect.left + rect.width / 2,
    });
  }, []);

  useEffect(() => {
    let timer = 0;
    const onChange = () => {
      window.clearTimeout(timer);
      timer = window.setTimeout(read, 180);
    };
    const onScroll = () => setSelected(null);
    document.addEventListener("selectionchange", onChange);
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      document.removeEventListener("selectionchange", onChange);
      window.removeEventListener("scroll", onScroll);
      window.clearTimeout(timer);
    };
  }, [read]);

  if (!selected) return null;

  const done = () => {
    window.getSelection()?.removeAllRanges();
    setSelected(null);
  };

  // Highlights the selection touches: selecting over one offers to remove it.
  const touched = annotations.filter(
    (a) =>
      a.node_id === selected.nodeId && a.end > a.start && a.start < selected.end && a.end > selected.start,
  );

  const above = selected.top > 64;
  const style: React.CSSProperties = {
    left: Math.min(Math.max(selected.left, 160), window.innerWidth - 160),
    top: above ? selected.top - 10 : selected.top + 34,
    transform: above ? "translate(-50%, -100%)" : "translate(-50%, 0)",
  };

  return (
    <div
      ref={toolbarRef}
      className="selection-toolbar"
      role="toolbar"
      aria-label="Selected text"
      style={style}
      // Keep the selection while pressing buttons.
      onPointerDown={(e) => e.preventDefault()}
    >
      <div className="swatches" role="group" aria-label="Highlight">
        {COLORS.map((c) => (
          <button
            key={c.value}
            type="button"
            className={`swatch hl-${c.value}`}
            aria-label={`Highlight ${c.label.toLowerCase()}`}
            title={`Highlight ${c.label.toLowerCase()}`}
            onClick={() => {
              void highlight({ ...selected, color: c.value });
              done();
            }}
          />
        ))}
      </div>
      {touched.length > 0 && (
        <button
          type="button"
          onClick={() => {
            void removeHighlights(touched.map((a) => a.id));
            done();
          }}
        >
          {touched.length === 1 ? "Remove highlight" : `Remove ${touched.length} highlights`}
        </button>
      )}
      <span className="toolbar-divider" aria-hidden="true" />
      <button
        type="button"
        onClick={async () => {
          const s = selected;
          done();
          const created = await highlight(s);
          if (created) {
            setEditingId(created.id);
            openPanel("notes");
          }
        }}
      >
        Note
      </button>
      {aiAvailable && (
        <>
          <button
            type="button"
            className="ai-action"
            onClick={() => {
              explain(selected.nodeId, selected.quote);
              done();
            }}
          >
            <Sparkles size={14} aria-hidden="true" />
            Explain
          </button>
          <button
            type="button"
            onClick={() => {
              setAskFocus({ nodeId: selected.nodeId, quote: selected.quote });
              openPanel("ai");
              done();
            }}
          >
            Ask
          </button>
        </>
      )}
      <button
        type="button"
        onClick={() => {
          draftCard({ answer: selected.quote, nodeId: selected.nodeId });
          done();
        }}
      >
        Card
      </button>
      <button
        type="button"
        onClick={() => {
          void navigator.clipboard?.writeText(selected.quote).then(() => announce("Copied."));
          done();
        }}
      >
        Copy
      </button>
    </div>
  );
}
