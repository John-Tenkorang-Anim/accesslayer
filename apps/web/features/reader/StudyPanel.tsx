"use client";

/**
 * The study panel: AI, Notes and Workspace.
 *
 * AI holds everything the model does in one conversation: the details of a
 * chosen figure, table or equation, "Explain simply", summaries and
 * questions. On wide screens the panel sits beside the text (and can be
 * hidden); on smaller screens it slides over the page as a sheet, opened
 * from the dock. Tabs follow the WAI-ARIA tabs pattern.
 */

import {
  ArrowUp,
  Calculator,
  Download,
  Layers,
  NotebookPen,
  Pencil,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";

import { type Annotation, type HighlightColor, READING_LEVELS } from "@/lib/api";
import { type NoteSection, exportPdf, exportWord } from "@/lib/notesExport";

import { BlockInsight } from "./Insights";
import { type PanelTab, useStudy } from "./StudyContext";
import { Workspace } from "./Workspace";

const TABS: { key: PanelTab; label: string }[] = [
  { key: "ai", label: "AI" },
  { key: "notes", label: "Notes" },
  { key: "workspace", label: "Workspace" },
];

export function StudyDock() {
  const { openPanel, panelOpen, tab, annotations, closePanel } = useStudy();
  return (
    <nav className="study-dock" aria-label="Study tools">
      {TABS.map((t) => {
        const active = panelOpen && tab === t.key;
        return (
          <button
            key={t.key}
            type="button"
            aria-pressed={active}
            onClick={() => (active ? closePanel() : openPanel(t.key))}
          >
            <TabIcon tab={t.key} size={20} />
            <span>
              {t.label}
              {t.key === "notes" && annotations.length > 0 && (
                <span className="dock-count"> {annotations.length}</span>
              )}
            </span>
          </button>
        );
      })}
    </nav>
  );
}

export function StudyPanel() {
  const { panelOpen, tab, openPanel, closePanel } = useStudy();
  const baseId = useId();
  const tabRefs = useRef<Record<string, HTMLButtonElement | null>>({});
  const panelRef = useRef<HTMLElement>(null);

  // Escape closes the panel (and returns focus to the page).
  useEffect(() => {
    if (!panelOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && panelRef.current?.contains(document.activeElement)) closePanel();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [panelOpen, closePanel]);

  // Focus the active tab when the panel opens, unless what opened it already
  // put focus inside (a new note, a practice card).
  useEffect(() => {
    if (!panelOpen || panelRef.current?.contains(document.activeElement)) return;
    tabRefs.current[tab]?.focus({ preventScroll: true });
  }, [panelOpen, tab]);

  function onTabKey(e: React.KeyboardEvent, index: number) {
    const delta = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    if (!delta) return;
    e.preventDefault();
    const next = TABS[(index + delta + TABS.length) % TABS.length];
    openPanel(next.key);
  }

  return (
    <>
      {panelOpen && <div className="sheet-backdrop" onClick={closePanel} aria-hidden="true" />}
      {/* Visibility is CSS: beside the text on wide screens (unless hidden in
          settings), a sheet on small ones only while open. */}
      <aside ref={panelRef} className="study-panel" data-open={panelOpen} aria-label="Study panel" id="study-panel">
        <div className="panel-header">
          <div className="tabs" role="tablist" aria-label="Study tools">
            {TABS.map((t, i) => (
              <button
                key={t.key}
                ref={(el) => {
                  tabRefs.current[t.key] = el;
                }}
                type="button"
                role="tab"
                id={`${baseId}-tab-${t.key}`}
                aria-selected={tab === t.key}
                aria-controls={`${baseId}-panel`}
                tabIndex={tab === t.key ? 0 : -1}
                onClick={() => openPanel(t.key)}
                onKeyDown={(e) => onTabKey(e, i)}
              >
                <TabIcon tab={t.key} size={15} />
                {t.label}
              </button>
            ))}
          </div>
          <button type="button" className="icon-button" aria-label="Close study panel" title="Close" onClick={closePanel}>
            <X size={18} aria-hidden="true" />
          </button>
        </div>
        <div
          id={`${baseId}-panel`}
          role="tabpanel"
          aria-labelledby={`${baseId}-tab-${tab}`}
          className="panel-body"
          data-tab={tab}
        >
          {tab === "ai" && <AiTab />}
          {tab === "notes" && <NotesTab />}
          {tab === "workspace" && <Workspace />}
        </div>
      </aside>
    </>
  );
}

// --- AI ------------------------------------------------------------------------------

function AiTab() {
  const { aiAvailable } = useStudy();
  return (
    <div className="ai-tab">
      <BlockInsight />
      {aiAvailable ? <Conversation /> : <AiOff />}
    </div>
  );
}

function AiOff() {
  return (
    <div className="empty-state">
      <p className="empty-title">No AI model connected</p>
      <p>
        Connect one in <a href="/settings?show=ai">Settings</a>.
      </p>
    </div>
  );
}

const SUGGESTIONS = [
  "What is the main finding?",
  "Which words should I learn first?",
  "How did they find this out?",
];

function Conversation() {
  const { chat, ask, asking, explain, askFocus, setAskFocus, webSearchAvailable, level, setLevel, selectedId } =
    useStudy();
  const [question, setQuestion] = useState("");
  const [web, setWeb] = useState(false);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const logRef = useRef<HTMLOListElement>(null);
  const levelId = useId();

  useEffect(() => {
    logRef.current?.lastElementChild?.scrollIntoView({ block: "nearest" });
  }, [chat]);

  async function send(text: string) {
    const q = text.trim();
    if (!q || asking) return;
    setQuestion("");
    await ask(q, web);
    inputRef.current?.focus();
  }

  return (
    <div className="conversation">
      {chat.length === 0 && !selectedId && (
        <div className="suggestions">
          <button type="button" className="chip chip-ai" onClick={() => explain(null)}>
            <Sparkles size={14} aria-hidden="true" />
            Summarize the whole document
          </button>
          {SUGGESTIONS.map((s) => (
            <button key={s} type="button" className="chip" onClick={() => void send(s)}>
              {s}
            </button>
          ))}
        </div>
      )}

      {chat.length > 0 && (
        <ol ref={logRef} className="chat" aria-label="Conversation" aria-live="polite">
          {chat.map((m) => (
            <li
              key={m.id}
              className={`bubble bubble-${m.role}${m.status === "error" ? " bubble-error" : ""}${m.status === "loading" ? " loading" : ""}`}
            >
              <span className="visually-hidden">{m.role === "user" ? "You: " : "AI: "}</span>
              {m.focus &&
                (m.nodeId ? (
                  <a className="bubble-focus" href={`#${m.nodeId}`}>
                    “{truncate(m.focus, 80)}”
                  </a>
                ) : (
                  <span className="bubble-focus">“{truncate(m.focus, 80)}”</span>
                ))}
              {m.status === "loading" ? (
                <p>Thinking…</p>
              ) : (
                m.text.split(/\n{2,}/).map((p, j) => <p key={j}>{p}</p>)
              )}
              {m.terms && m.terms.length > 0 && (
                <dl className="terms">
                  {m.terms.map((t) => (
                    <div key={t.term}>
                      <dt>{t.term}</dt>
                      <dd>{t.meaning}</dd>
                    </div>
                  ))}
                </dl>
              )}
              {m.sources && m.sources.length > 0 && (
                <div className="sources">
                  <p className="sources-title">From the web</p>
                  <ul>
                    {m.sources.map((s) => (
                      <li key={s.url}>
                        <a href={s.url} target="_blank" rel="noreferrer">
                          {s.title}
                        </a>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {m.role === "assistant" && !m.status && <span className="ai-note">AI · can make mistakes</span>}
            </li>
          ))}
        </ol>
      )}

      <form
        className="composer"
        onSubmit={(e) => {
          e.preventDefault();
          void send(question);
        }}
      >
        {askFocus && (
          <p className="focus-chip">
            <span>
              About{" "}
              {askFocus.quote ? `“${truncate(askFocus.quote, 70)}”` : <a href={`#${askFocus.nodeId}`}>the passage you chose</a>}
            </span>
            <button
              type="button"
              className="icon-button"
              aria-label="Ask about the whole document instead"
              onClick={() => setAskFocus(null)}
            >
              <X size={14} aria-hidden="true" />
            </button>
          </p>
        )}
        <label htmlFor="ask-input" className="visually-hidden">
          Ask about this document
        </label>
        <div className="composer-box">
          <textarea
            id="ask-input"
            ref={inputRef}
            rows={2}
            value={question}
            placeholder="Ask about this document…"
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                void send(question);
              }
            }}
          />
          <button
            type="submit"
            className="composer-send"
            aria-label="Send"
            aria-disabled={asking || !question.trim()}
          >
            <ArrowUp size={16} aria-hidden="true" />
          </button>
        </div>
        <div className="composer-row">
          <label htmlFor={levelId} className="composer-level">
            <span>Level</span>
            <select id={levelId} value={level} onChange={(e) => setLevel(e.target.value as typeof level)}>
              {READING_LEVELS.map((l) => (
                <option key={l.value} value={l.value}>
                  {l.label}
                </option>
              ))}
            </select>
          </label>
          {webSearchAvailable && (
            <label className="toggle">
              <input type="checkbox" checked={web} onChange={(e) => setWeb(e.target.checked)} />
              <span>Search the web</span>
            </label>
          )}
        </div>
      </form>
    </div>
  );
}

function plural(n: number, word: string): string {
  return `${n} ${word}${n === 1 ? "" : "s"}`;
}

function truncate(text: string, max: number): string {
  return text.length > max ? `${text.slice(0, max - 1).trimEnd()}…` : text;
}

// --- Notes -------------------------------------------------------------------------------

const COLORS: HighlightColor[] = ["yellow", "green", "blue", "pink", "purple"];
type NoteFilter = "all" | "highlights" | "notes";
const FILTERS: { value: NoteFilter; label: string }[] = [
  { value: "all", label: "All" },
  { value: "highlights", label: "Highlights" },
  { value: "notes", label: "Notes" },
];

/** The section heading nearest above the top third of the window. */
function sectionInView(sections: { id: string }[]): string | null {
  let current: string | null = sections[0]?.id ?? null;
  for (const section of sections) {
    const el = document.getElementById(section.id);
    if (el && el.getBoundingClientRect().top < window.innerHeight * 0.35) current = section.id;
  }
  return current;
}

function NoteComposer() {
  const { sections, pinNote } = useStudy();
  const [text, setText] = useState("");
  const [about, setAbout] = useState<string>("");
  const [saving, setSaving] = useState(false);
  const textId = useId();
  const aboutId = useId();

  async function save() {
    const note = text.trim();
    const target =
      about ||
      sectionInView(sections) ||
      document.querySelector<HTMLElement>("[data-passage]")?.dataset.passage;
    if (!note || !target || saving) return;
    setSaving(true);
    if (await pinNote(target, note)) setText("");
    setSaving(false);
  }

  return (
    <form
      className="note-composer"
      onSubmit={(e) => {
        e.preventDefault();
        void save();
      }}
    >
      <label htmlFor={textId} className="visually-hidden">
        New note
      </label>
      <textarea
        id={textId}
        rows={2}
        value={text}
        placeholder="Add a note…"
        onFocus={() => {
          if (!about) setAbout(sectionInView(sections) ?? "");
        }}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) void save();
        }}
      />
      {text.trim() && (
        <div className="note-composer-row">
          {sections.length > 0 && (
            <label htmlFor={aboutId} className="note-about">
              <span>On</span>
              <select id={aboutId} value={about} onChange={(e) => setAbout(e.target.value)}>
                <option value="">The section I’m reading</option>
                {sections.map((sec) => (
                  <option key={sec.id} value={sec.id}>
                    {sec.title.length > 60 ? `${sec.title.slice(0, 59)}…` : sec.title}
                  </option>
                ))}
              </select>
            </label>
          )}
          <button type="submit" className="button button-small" aria-disabled={saving}>
            Save
          </button>
        </div>
      )}
    </form>
  );
}

function NotesTab() {
  const { annotations, sections, sectionOf } = useStudy();
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<NoteFilter>("all");
  const filterName = useId();

  const sectionIndex = new Map(sections.map((sec, i) => [sec.id, i]));
  const sectionFor = (nodeId: string) =>
    sectionIndex.has(nodeId) ? nodeId : (sectionOf[nodeId] ?? "");
  const titleOf = (id: string) => sections.find((sec) => sec.id === id)?.title ?? "Before the first section";

  function grouped(items: Annotation[]) {
    const groups = new Map<string, Annotation[]>();
    for (const a of items) {
      const key = sectionFor(a.node_id);
      groups.set(key, [...(groups.get(key) ?? []), a]);
    }
    return [...groups.entries()].sort(([x], [y]) => (sectionIndex.get(x) ?? -1) - (sectionIndex.get(y) ?? -1));
  }

  const q = query.trim().toLowerCase();
  const visible = annotations.filter((a) => {
    const isHighlight = a.end > a.start;
    if (filter === "highlights" && !isHighlight) return false;
    if (filter === "notes" && !a.note) return false;
    return !q || `${isHighlight ? a.quote : ""} ${a.note ?? ""}`.toLowerCase().includes(q);
  });

  const exportSections = (): NoteSection[] =>
    grouped(annotations).map(([key, items]) => ({
      title: titleOf(key),
      items: items.map((a) => ({ quote: a.end > a.start ? a.quote.replace(/\s+/g, " ") : null, note: a.note })),
    }));
  const docTitle = () => document.getElementById("document-title")?.textContent?.trim() || "Document";

  return (
    <div className="stack notes">
      <NoteComposer />
      {annotations.length === 0 ? (
        <div className="empty-state">
          <p className="empty-title">No notes yet</p>
          <p>Select text to highlight it or add a note.</p>
        </div>
      ) : (
        <>
          <div className="notes-tools">
            <label className="visually-hidden" htmlFor={`${filterName}-q`}>
              Search your notes
            </label>
            <input
              id={`${filterName}-q`}
              type="search"
              placeholder="Search notes"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
            <NotesExport onWord={() => void exportWord(docTitle(), exportSections())} onPdf={() => exportPdf(docTitle(), exportSections())} />
          </div>
          <fieldset className="segmented segmented-radio">
            <legend className="visually-hidden">Show</legend>
            {FILTERS.map((f) => (
              <label key={f.value}>
                <input
                  type="radio"
                  name={filterName}
                  value={f.value}
                  checked={filter === f.value}
                  onChange={() => setFilter(f.value)}
                />
                <span>{f.label}</span>
              </label>
            ))}
          </fieldset>
          {visible.length === 0 && <p className="hint">Nothing matches.</p>}
          {grouped(visible).map(([key, items]) => (
            <section key={key || "start"} className="notes-group" aria-label={titleOf(key)}>
              <h3 className="notes-section">{key ? <a href={`#${key}`}>{titleOf(key)}</a> : titleOf(key)}</h3>
              <ol className="notes-list">
                {items.map((a) => (
                  <NoteCard key={a.id} a={a} />
                ))}
              </ol>
            </section>
          ))}
          <p className="hint notes-count">
            {plural(annotations.filter((a) => a.end > a.start).length, "highlight")} ·{" "}
            {plural(annotations.filter((a) => a.note).length, "note")}
          </p>
        </>
      )}
    </div>
  );
}

/** A note as a comment: the highlighted words quiet above, your note in front. */
function NoteCard({ a }: { a: Annotation }) {
  const { editingId, setEditingId, updateNote, removeAnnotation, recolor, draftCard } = useStudy();
  const isHighlight = a.end > a.start;
  const editing = editingId === a.id;
  const when = new Date(a.created_at).toLocaleDateString(undefined, { month: "short", day: "numeric" });

  return (
    <li className="comment" data-color={a.color}>
      <div className="comment-head">
        <span className={`comment-dot hl-${a.color}`} aria-hidden="true" />
        <span className="comment-when">{when}</span>
        <div className="comment-tools">
          {!editing && (
            <button type="button" className="icon-button" aria-label={a.note ? "Edit note" : "Add note"} title={a.note ? "Edit" : "Add note"} onClick={() => setEditingId(a.id)}>
              <Pencil size={14} aria-hidden="true" />
            </button>
          )}
          <button
            type="button"
            className="icon-button"
            aria-label="Make a practice card"
            title="Make a card"
            onClick={() =>
              draftCard(isHighlight ? { answer: a.quote, nodeId: a.node_id } : { question: a.note ?? "", nodeId: a.node_id })
            }
          >
            <Layers size={14} aria-hidden="true" />
          </button>
          <button
            type="button"
            className="icon-button danger"
            aria-label={isHighlight ? "Remove highlight" : "Delete note"}
            title="Delete"
            onClick={() => void removeAnnotation(a.id)}
          >
            <Trash2 size={14} aria-hidden="true" />
          </button>
        </div>
      </div>
      {isHighlight && (
        <a href={`#${a.node_id}`} className="comment-quote">
          {truncate(a.quote, 160)}
        </a>
      )}
      {editing ? (
        <NoteEditor
          initial={a.note ?? ""}
          onSave={async (text) => {
            await updateNote(a.id, text);
            setEditingId(null);
          }}
          onCancel={() => setEditingId(null)}
        />
      ) : (
        a.note && <p className="comment-text">{a.note}</p>
      )}
      {isHighlight && editing && (
        <div className="swatches small" role="group" aria-label="Highlight color">
          {COLORS.map((c) => (
            <button
              key={c}
              type="button"
              className={`swatch hl-${c}`}
              aria-label={c}
              aria-pressed={a.color === c}
              onClick={() => void recolor(a.id, c)}
            />
          ))}
        </div>
      )}
    </li>
  );
}

function NotesExport({ onWord, onPdf }: { onWord: () => void; onPdf: () => void }) {
  const [open, setOpen] = useState(false);
  const menuId = useId();
  const wrapRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (!wrapRef.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, [open]);

  const pick = (run: () => void) => () => {
    setOpen(false);
    run();
  };

  return (
    <div className="menu-wrap" ref={wrapRef}>
      <button
        type="button"
        className="icon-button"
        aria-label="Export notes"
        title="Export notes"
        aria-expanded={open}
        aria-controls={menuId}
        onClick={() => setOpen((v) => !v)}
        onKeyDown={(e) => e.key === "Escape" && setOpen(false)}
      >
        <Download size={16} aria-hidden="true" />
      </button>
      <ul id={menuId} className="menu menu-small" hidden={!open} role="list">
        <li>
          <button type="button" onClick={pick(onWord)}>
            Word document (.docx)
          </button>
        </li>
        <li>
          <button type="button" onClick={pick(onPdf)}>
            PDF
          </button>
        </li>
      </ul>
    </div>
  );
}

function NoteEditor({
  initial,
  onSave,
  onCancel,
}: {
  initial: string;
  onSave: (text: string) => Promise<void>;
  onCancel: () => void;
}) {
  const [text, setText] = useState(initial);
  const ref = useRef<HTMLTextAreaElement>(null);
  const id = useId();
  useEffect(() => ref.current?.focus(), []);
  return (
    <form
      className="note-editor"
      onSubmit={(e) => {
        e.preventDefault();
        void onSave(text);
      }}
    >
      <label htmlFor={id} className="visually-hidden">
        Note
      </label>
      <textarea
        id={id}
        ref={ref}
        value={text}
        rows={3}
        placeholder="Write a note…"
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) void onSave(text);
          if (e.key === "Escape") {
            e.stopPropagation();
            onCancel();
          }
        }}
      />
      <div className="row-end">
        <button type="button" className="button button-plain button-small" onClick={onCancel}>
          Cancel
        </button>
        <button type="submit" className="button button-small">
          Save
        </button>
      </div>
    </form>
  );
}

// --- Icons ---------------------------------------------------------------------------------

function TabIcon({ tab, size }: { tab: PanelTab; size: number }) {
  const props = { size, "aria-hidden": true as const };
  switch (tab) {
    case "ai":
      return <Sparkles {...props} />;
    case "notes":
      return <NotebookPen {...props} />;
    case "workspace":
      return <Calculator {...props} />;
  }
}
