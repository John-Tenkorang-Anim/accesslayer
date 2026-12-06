"use client";

/**
 * The reader's top bar tools.
 *
 * - View: the accessible version, the original PDF, or both side by side.
 * - Search: finds words in the document, highlights every match, and steps
 *   through them with Enter (Shift+Enter goes back). Matches are announced.
 * - Read aloud: the browser's own speech, from the first paragraph on screen,
 *   at the "Read-aloud speed" preference. The paragraph being read is marked.
 * - Export: an accessible HTML copy, the Semantic IR as JSON, or the original.
 * - Panel: show or hide the Insights panel beside the text (wide screens).
 */

import {
  Columns2,
  Download,
  FileText,
  PanelRightOpen,
  Pause,
  Search,
  Volume2,
} from "lucide-react";
import { useCallback, useEffect, useId, useRef, useState } from "react";

import { PUBLIC_API_URL, originalPdfUrl } from "@/lib/api";
import { setPreference } from "@/lib/preferences";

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

export function ReaderFrame({ children }: { children: React.ReactNode }) {
  const { view } = useStudy();
  return (
    <div className="reader" data-view={view}>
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
  const [status, setStatus] = useState("");
  const lastQuery = useRef("");
  const inputId = useId();

  const clear = useCallback(() => {
    highlights()?.registry.delete("search");
    highlights()?.registry.delete("search-current");
    setRanges([]);
    setIndex(-1);
    setStatus("");
    lastQuery.current = "";
  }, []);

  useEffect(() => clear, [clear]);

  function go(direction: 1 | -1) {
    const fresh = query !== lastQuery.current;
    let found = ranges;
    if (fresh) {
      found = findRanges(query);
      lastQuery.current = query;
      setRanges(found);
      const hl = highlights();
      if (hl) hl.registry.set("search", new hl.Highlight(...found));
    }
    if (found.length === 0) {
      setIndex(-1);
      const message =
        query.trim().length < 2 ? "Type at least two letters." : `No matches for “${query.trim()}”.`;
      setStatus(query.trim() ? "No matches" : "");
      announce(message);
      return;
    }
    const target = fresh
      ? direction === 1
        ? 0
        : found.length - 1
      : (index + direction + found.length) % found.length;
    setIndex(target);
    const range = found[target];
    const hl = highlights();
    if (hl) hl.registry.set("search-current", new hl.Highlight(range));
    range.startContainer.parentElement?.scrollIntoView({ block: "center" });
    const text = range.startContainer.textContent ?? "";
    const context = text.slice(Math.max(0, range.startOffset - 40), range.endOffset + 60).trim();
    setStatus(`${target + 1} of ${found.length}`);
    announce(`Match ${target + 1} of ${found.length}: ${context}`);
  }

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
        placeholder="Search in document…"
        value={query}
        autoComplete="off"
        onChange={(e) => {
          setQuery(e.target.value);
          if (!e.target.value) clear();
        }}
        onKeyDown={(e) => {
          if (e.key === "Enter") {
            e.preventDefault();
            go(e.shiftKey ? -1 : 1);
          }
          if (e.key === "Escape" && query) {
            e.preventDefault();
            setQuery("");
            clear();
          }
        }}
      />
      <span className="doc-search-status" aria-hidden="true">
        {status}
      </span>
    </form>
  );
}

// --- Read aloud -----------------------------------------------------------------------

export function ReadAloudButton() {
  const { announce } = useStudy();
  const [supported, setSupported] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const queue = useRef<Element[]>([]);
  const current = useRef<Element | null>(null);

  useEffect(() => {
    setSupported("speechSynthesis" in window);
    return () => {
      if ("speechSynthesis" in window) window.speechSynthesis.cancel();
    };
  }, []);

  const stop = useCallback(() => {
    queue.current = [];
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
    announce("Reading aloud. Press Stop reading to stop.");
    speakNext();
  }

  if (!supported) return null;
  return (
    <button
      type="button"
      className="tool-button"
      aria-pressed={speaking}
      onClick={() => (speaking ? stop() : start())}
    >
      {speaking ? <Pause size={16} aria-hidden="true" /> : <Volume2 size={16} aria-hidden="true" />}
      <span className="tool-label">{speaking ? "Stop reading" : "Read aloud"}</span>
    </button>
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
            <span className="menu-hint">This page as a file that works offline</span>
          </button>
        </li>
        <li>
          <a href={`${PUBLIC_API_URL}/documents/${encodeURIComponent(documentId)}/semantic`} target="_blank" rel="noreferrer">
            Semantic IR (JSON)
            <span className="menu-hint">The structure, for developers and tools</span>
          </a>
        </li>
        <li>
          <a href={originalPdfUrl(documentId)}>
            Original PDF
            <span className="menu-hint">The file as it was uploaded</span>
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
      className="icon-button panel-toggle"
      aria-pressed={shown}
      aria-controls="study-panel"
      aria-label="Insights panel"
      title={shown ? "Hide the panel" : "Show the panel"}
      onClick={() => {
        if (shown) {
          closePanel();
          setPreference("panel", "hide");
        } else {
          openPanel(tab);
        }
      }}
    >
      <PanelRightOpen size={18} aria-hidden="true" />
    </button>
  );
}
