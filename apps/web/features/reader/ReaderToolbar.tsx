"use client";

/**
 * The reader's top bar tools.
 *
 * - View: the accessible version, the original PDF, or both side by side.
 * - Search: finds words as you type, highlights every match, shows "3 of 12",
 *   and steps through them with the arrows or Enter (Shift+Enter goes back).
 * - Read aloud: the browser's own speech, from the first paragraph on screen,
 *   with a playback speed that changes at once. The paragraph being read is marked.
 * - Export: an accessible HTML copy, the Semantic IR as JSON, or the original.
 * - Panel: show or hide the study panel (AI, notes, workspace) beside the text.
 */

import {
  ChevronDown,
  ChevronUp,
  Columns2,
  Download,
  FileText,
  NotebookTabs,
  Pause,
  Search,
  Volume2,
  X,
} from "lucide-react";
import { useCallback, useEffect, useId, useRef, useState } from "react";

import { PUBLIC_API_URL, originalPdfUrl } from "@/lib/api";
import { SPEECH_RATES, load, setPreference } from "@/lib/preferences";

import { type ReaderView, useStudy } from "./StudyContext";

const READABLE =
  "article :is(h1, h2, h3, h4, h5, h6, .passage-text, figcaption, .equation-spoken, li, .footnote)";

// --- View -----------------------------------------------------------------------------

const VIEWS: { value: ReaderView; label: string; Icon: typeof FileText }[] = [
  { value: "accessible", label: "Accessible", Icon: FileText },
  { value: "original", label: "Original", Icon: FileText },
  { value: "split", label: "Side by side", Icon: Columns2 },
];

export function ViewSwitch() {
  const { view, setView, announce } = useStudy();
  const name = useId();
  return (
    <div className="segmented segmented-radio view-switch" role="radiogroup" aria-label="View">
      {VIEWS.map(({ value, label }) => (
        <label key={value}>
          <input
            type="radio"
            name={name}
            value={value}
            checked={view === value}
            onChange={() => {
              setView(value);
              announce(
                value === "accessible"
                  ? "Showing the accessible version."
                  : value === "original"
                    ? "Showing the original PDF."
                    : "Showing the accessible version and the original side by side.",
              );
            }}
          />
          <span>{label}</span>
        </label>
      ))}
    </div>
  );
}

/** The original PDF, loaded only when a view needs it. */
export function OriginalView({ documentId }: { documentId: string }) {
  const { view } = useStudy();
  if (view === "accessible") return null;
  return (
    <section className="original-view" aria-label="Original PDF">
      <iframe title="Original PDF" src={originalPdfUrl(documentId)} />
    </section>
  );
}

/**
 * The reader's frame. While the AI tab is about one block (a figure, table,
 * equation or passage), the rest of the text dims so that block stands out:
 * a focus state. Escape, or closing the panel, ends it.
 */
export function ReaderFrame({ children }: { children: React.ReactNode }) {
  const { view, panelOpen, tab, selectedId, askFocus, select } = useStudy();
  const focusId = panelOpen && tab === "ai" ? (selectedId ?? askFocus?.nodeId ?? null) : null;

  useEffect(() => {
    if (!focusId) return;
    const el = document.getElementById(focusId);
    // Mark the article's child that holds the block (the block itself, or its wrapper).
    const target = el?.closest("article > *") ?? el;
    target?.setAttribute("data-focused", "true");
    target?.scrollIntoView({ block: "nearest", behavior: "smooth" });
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && selectedId && !(e.target as HTMLElement).closest("#study-panel")) select(null);
    };
    document.addEventListener("keydown", onKey);
    return () => {
      target?.removeAttribute("data-focused");
      document.removeEventListener("keydown", onKey);
    };
  }, [focusId, selectedId, select]);

  return (
    <div className="reader" data-view={view} data-focus={focusId ? "true" : undefined}>
      {children}
    </div>
  );
}

// --- Search ---------------------------------------------------------------------------

type HighlightRegistry = { set: (k: string, v: unknown) => void; delete: (k: string) => void };
type HighlightCtor = new (...ranges: Range[]) => unknown;

function highlights(): { registry: HighlightRegistry; Highlight: HighlightCtor } | null {
  const css = (globalThis as { CSS?: { highlights?: HighlightRegistry } }).CSS;
  const Highlight = (globalThis as { Highlight?: HighlightCtor }).Highlight;
  return css?.highlights && Highlight ? { registry: css.highlights, Highlight } : null;
}

function findRanges(query: string): Range[] {
  const article = document.querySelector("main article");
  if (!article || query.trim().length < 2) return [];
  const needle = query.trim().toLocaleLowerCase();
  const walker = document.createTreeWalker(article, NodeFilter.SHOW_TEXT, {
    acceptNode: (node) =>
      node.parentElement?.closest("button, .block-actions, .visually-hidden, script, style, math")
        ? NodeFilter.FILTER_REJECT
        : NodeFilter.FILTER_ACCEPT,
  });
  const ranges: Range[] = [];
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const text = (node.textContent ?? "").toLocaleLowerCase();
    for (let at = text.indexOf(needle); at !== -1; at = text.indexOf(needle, at + needle.length)) {
      const range = document.createRange();
      range.setStart(node, at);
      range.setEnd(node, at + needle.length);
      ranges.push(range);
      if (ranges.length >= 500) return ranges;
    }
  }
  return ranges;
}

export function DocumentSearch() {
  const { announce } = useStudy();
  const [query, setQuery] = useState("");
  const [ranges, setRanges] = useState<Range[]>([]);
  const [index, setIndex] = useState(-1);
  const inputId = useId();

  const show = useCallback((found: Range[], target: number) => {
    setIndex(target);
    const range = found[target];
    if (!range) return;
    const hl = highlights();
    if (hl) hl.registry.set("search-current", new hl.Highlight(range));
    range.startContainer.parentElement?.scrollIntoView({ block: "center" });
  }, []);

  const clear = useCallback(() => {
    highlights()?.registry.delete("search");
    highlights()?.registry.delete("search-current");
    setRanges([]);
    setIndex(-1);
  }, []);

  useEffect(() => clear, [clear]);

  // Search as you type, like a browser's find bar: every match is
  // highlighted and the first one below the top of the window is selected.
  useEffect(() => {
    if (query.trim().length < 2) {
      clear();
      return;
    }
    const timer = setTimeout(() => {
      const found = findRanges(query);
      setRanges(found);
      const hl = highlights();
      if (hl) hl.registry.set("search", new hl.Highlight(...found));
      if (found.length === 0) {
        highlights()?.registry.delete("search-current");
        setIndex(-1);
        announce("No results.");
        return;
      }
      const below = found.findIndex((r) => r.getBoundingClientRect().top > 80);
      const first = below === -1 ? 0 : below;
      show(found, first);
      announce(`${found.length} ${found.length === 1 ? "result" : "results"}.`);
    }, 150);
    return () => clearTimeout(timer);
  }, [query, clear, show, announce]);

  function step(direction: 1 | -1) {
    if (ranges.length === 0) return;
    const target = (index + direction + ranges.length) % ranges.length;
    show(ranges, target);
    const range = ranges[target];
    const text = range.startContainer.textContent ?? "";
    const context = text.slice(Math.max(0, range.startOffset - 40), range.endOffset + 60).trim();
    announce(`${target + 1} of ${ranges.length}: ${context}`);
  }

  const searching = query.trim().length >= 2;

  return (
    <form
      role="search"
      aria-label="Search in this document"
      className="doc-search"
      onSubmit={(e) => {
        e.preventDefault();
      }}
    >
      <Search size={16} aria-hidden="true" className="doc-search-icon" />
      <label htmlFor={inputId} className="visually-hidden">
        Search in this document
      </label>
      <input
        id={inputId}
        type="search"
        placeholder="Search in document"
        value={query}
        autoComplete="off"
        onChange={(e) => setQuery(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter") {
            e.preventDefault();
            step(e.shiftKey ? -1 : 1);
          }
          if (e.key === "Escape" && query) {
            e.preventDefault();
            setQuery("");
          }
        }}
      />
      {searching && (
        <div className="doc-search-tools">
          <span className="doc-search-status" aria-hidden="true">
            {ranges.length === 0 ? "0 results" : `${index + 1} of ${ranges.length}`}
          </span>
          <button type="button" className="icon-button" aria-label="Previous result" title="Previous (Shift+Enter)" onClick={() => step(-1)} disabled={ranges.length === 0}>
            <ChevronUp size={16} aria-hidden="true" />
          </button>
          <button type="button" className="icon-button" aria-label="Next result" title="Next (Enter)" onClick={() => step(1)} disabled={ranges.length === 0}>
            <ChevronDown size={16} aria-hidden="true" />
          </button>
          <button type="button" className="icon-button" aria-label="Clear search" onClick={() => setQuery("")}>
            <X size={16} aria-hidden="true" />
          </button>
        </div>
      )}
    </form>
  );
}

// --- Read aloud -----------------------------------------------------------------------

export function ReadAloudButton() {
  const { announce } = useStudy();
  const [supported, setSupported] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [rate, setRate] = useState("1");
  const queue = useRef<Element[]>([]);
  const current = useRef<Element | null>(null);
  const utteranceRef = useRef<SpeechSynthesisUtterance | null>(null);

  useEffect(() => {
    setSupported("speechSynthesis" in window);
    setRate(load().speechRate);
    return () => {
      if ("speechSynthesis" in window) window.speechSynthesis.cancel();
    };
  }, []);

  const stop = useCallback(() => {
    queue.current = [];
    if (utteranceRef.current) utteranceRef.current.onend = null;
    window.speechSynthesis.cancel();
    current.current?.removeAttribute("data-speaking");
    current.current = null;
    setSpeaking(false);
  }, []);

  const speakNext = useCallback(() => {
    current.current?.removeAttribute("data-speaking");
    const next = queue.current.shift();
    if (!next) {
      stop();
      announce("Finished reading.");
      return;
    }
    // Read the words, not the signposts: citation marks and note pins are skipped.
    const copy = next.cloneNode(true) as HTMLElement;
    copy.querySelectorAll(".cite-wrap, .note-pin").forEach((el) => el.remove());
    const text = (copy.textContent ?? "").replace(/\s+/g, " ").trim();
    if (!text) {
      speakNext();
      return;
    }
    current.current = next;
    next.setAttribute("data-speaking", "true");
    next.scrollIntoView({ block: "center" });
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.rate = Number(document.documentElement.dataset.speechRate) || 1;
    utterance.lang = document.querySelector("main article")?.getAttribute("lang") || "en";
    utterance.onend = speakNext;
    utterance.onerror = (e) => {
      if (e.error !== "interrupted" && e.error !== "canceled") stop();
    };
    utteranceRef.current = utterance;
    window.speechSynthesis.speak(utterance);
  }, [announce, stop]);

  function start() {
    const all = [...document.querySelectorAll(READABLE)].filter(
      (el) =>
        (!el.closest(".block-actions") && el.getClientRects().length > 0) ||
        el.matches(".equation-spoken"),
    );
    const top = 80;
    const from = all.findIndex((el) => el.getBoundingClientRect().bottom > top);
    queue.current = all.slice(Math.max(0, from));
    setSpeaking(true);
    announce("Reading aloud.");
    speakNext();
  }

  /** A new speed takes effect at once: the passage being read starts again at it. */
  function changeRate(value: string) {
    setRate(value);
    setPreference("speechRate", value);
    if (speaking && current.current) {
      queue.current.unshift(current.current);
      if (utteranceRef.current) utteranceRef.current.onend = null;
      window.speechSynthesis.cancel();
      speakNext();
    }
  }

  if (!supported) return null;
  return (
    <div className="read-aloud">
      <button
        type="button"
        className="tool-button"
        aria-pressed={speaking}
        onClick={() => (speaking ? stop() : start())}
      >
        {speaking ? <Pause size={16} aria-hidden="true" /> : <Volume2 size={16} aria-hidden="true" />}
        <span className="tool-label">{speaking ? "Stop" : "Read aloud"}</span>
      </button>
      <SpeedMenu rate={rate} onChange={changeRate} />
    </div>
  );
}

function SpeedMenu({ rate, onChange }: { rate: string; onChange: (rate: string) => void }) {
  const [open, setOpen] = useState(false);
  const menuId = useId();
  const wrapRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (!wrapRef.current?.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpen(false);
        buttonRef.current?.focus();
      }
    };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <div className="menu-wrap" ref={wrapRef}>
      <button
        ref={buttonRef}
        type="button"
        className="tool-button speed-button"
        aria-label={`Playback speed, ${rate} times`}
        title="Playback speed"
        aria-expanded={open}
        aria-controls={menuId}
        onClick={() => setOpen((v) => !v)}
      >
        {rate}×
      </button>
      <ul id={menuId} className="menu menu-small" hidden={!open} role="list" aria-label="Playback speed">
        {SPEECH_RATES.map((r) => (
          <li key={r}>
            <button
              type="button"
              aria-pressed={r === rate}
              onClick={() => {
                onChange(r);
                setOpen(false);
                buttonRef.current?.focus();
              }}
            >
              {r}×
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

// --- Export ---------------------------------------------------------------------------

export function ExportMenu({ documentId, title }: { documentId: string; title: string }) {
  const [open, setOpen] = useState(false);
  const menuId = useId();
  const wrapRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (!wrapRef.current?.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpen(false);
        buttonRef.current?.focus();
      }
    };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  function downloadHtml() {
    const article = document.querySelector("main article");
    if (!article) return;
    const copy = article.cloneNode(true) as HTMLElement;
    copy
      .querySelectorAll("button, dialog, .block-more, .figure-actions, .block-toolbar, .passage-menu, .header-actions, .equation-spoken")
      .forEach((el) => el.remove());
    copy.querySelectorAll("img").forEach((img) => img.setAttribute("src", (img as HTMLImageElement).src));
    const lang = article.getAttribute("lang") || "en";
    const html = `<!DOCTYPE html>
<html lang="${lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${escapeHtml(title)}</title>
<style>
body{font:1.0625rem/1.7 system-ui,sans-serif;max-width:44rem;margin:2rem auto;padding:0 1rem;color:#18181b}
figure{margin:2rem 0}img{max-width:100%;height:auto;background:#fff}
figcaption{color:#52525b;font-size:.92rem}table{border-collapse:collapse;width:100%}
th,td{border-bottom:1px solid #e4e4e7;padding:.4rem .6rem;text-align:left}
.page-marker{color:#52525b;font-size:.8rem;text-align:center}.table-list-view{display:none}
</style>
</head>
<body>
<main>
${copy.outerHTML}
</main>
<p><small>Exported from AccessLayer. Figures link to the AccessLayer server they came from.</small></p>
</body>
</html>`;
    const url = URL.createObjectURL(new Blob([html], { type: "text/html" }));
    const link = Object.assign(document.createElement("a"), {
      href: url,
      download: `${title.replace(/[^\w]+/g, "-").replace(/^-|-$/g, "").toLowerCase() || "document"}.html`,
    });
    link.click();
    URL.revokeObjectURL(url);
    setOpen(false);
  }

  return (
    <div className="menu-wrap" ref={wrapRef}>
      <button
        ref={buttonRef}
        type="button"
        className="tool-button"
        aria-expanded={open}
        aria-controls={menuId}
        onClick={() => setOpen((v) => !v)}
      >
        <Download size={16} aria-hidden="true" />
        <span className="tool-label">Export</span>
      </button>
      <ul id={menuId} className="menu" hidden={!open} role="list">
        <li>
          <button type="button" onClick={downloadHtml}>
            Accessible HTML
            <span className="menu-hint">Works offline</span>
          </button>
        </li>
        <li>
          <a href={`${PUBLIC_API_URL}/documents/${encodeURIComponent(documentId)}/semantic`} target="_blank" rel="noreferrer">
            Semantic IR (JSON)
            <span className="menu-hint">For developers</span>
          </a>
        </li>
        <li>
          <a href={originalPdfUrl(documentId)}>
            Original PDF
            <span className="menu-hint">As uploaded</span>
          </a>
        </li>
      </ul>
    </div>
  );
}

function escapeHtml(text: string): string {
  return text.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c] ?? c);
}

// --- Panel toggle -----------------------------------------------------------------------

/** Show or hide the panel beside the text (wide screens; smaller ones use the dock). */
export function PanelToggle() {
  const { openPanel, closePanel, tab } = useStudy();
  const [shown, setShown] = useState(true);

  useEffect(() => {
    const root = document.documentElement;
    const read = () => setShown(root.dataset.panel !== "hide");
    read();
    const observer = new MutationObserver(read);
    observer.observe(root, { attributes: true, attributeFilter: ["data-panel"] });
    return () => observer.disconnect();
  }, []);

  return (
    <button
      type="button"
      className="tool-button panel-toggle"
      aria-pressed={shown}
      aria-controls="study-panel"
      title={shown ? "Hide AI, notes and workspace" : "Show AI, notes and workspace"}
      onClick={() => {
        if (shown) {
          closePanel();
          setPreference("panel", "hide");
        } else {
          openPanel(tab);
        }
      }}
    >
      <NotebookTabs size={16} aria-hidden="true" />
      <span className="tool-label">Study panel</span>
    </button>
  );
}
