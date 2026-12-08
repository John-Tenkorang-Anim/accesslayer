"use client";

/**
 * The context panel: Insights, Notes, Chat and Workspace.
 *
 * On wide screens it sits beside the text (and can be hidden); on smaller
 * screens it slides over the page as a sheet, opened from the dock at the
 * bottom of the screen. Tabs follow the WAI-ARIA tabs pattern (arrow keys
 * move between tabs).
 */

import { Calculator, Lightbulb, MessageSquare, NotebookPen, PanelRightClose } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";

import { READING_LEVELS, type HighlightColor } from "@/lib/api";

import { BlockInsight } from "./Insights";
import { type PanelTab, useStudy } from "./StudyContext";
import { Workspace } from "./Workspace";

const TABS: { key: PanelTab; label: string }[] = [
  { key: "insights", label: "Insights" },
  { key: "notes", label: "Notes" },
  { key: "chat", label: "Chat" },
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
            <TabIcon tab={t.key} />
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

  // Bring the panel into view and focus the active tab when it opens, unless
  // what opened it already put focus inside (a new note, a practice card).
  // Those run first, so taking focus here would pull it off the field.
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
                {t.label}
              </button>
            ))}
          </div>
          <button
            type="button"
            className="icon-button"
            aria-label="Close study panel"
            title="Hide panel"
            onClick={closePanel}
          >
            <PanelRightClose size={18} aria-hidden="true" />
          </button>
        </div>
        <div
          id={`${baseId}-panel`}
          role="tabpanel"
          aria-labelledby={`${baseId}-tab-${tab}`}
          className="panel-body"
        >
          {tab === "insights" && <InsightsTab />}
          {tab === "chat" && <AskTab />}
          {tab === "notes" && <NotesTab />}
          {tab === "workspace" && <Workspace />}
        </div>
      </aside>
    </>
  );
}

// --- Insights ------------------------------------------------------------------------

export function LevelPicker() {
  const { level, setLevel } = useStudy();
  const name = useId();
  return (
    <fieldset className="level-picker">
      <legend>Explain it for</legend>
      <div className="segmented segmented-radio">
        {READING_LEVELS.map((l) => (
          <label key={l.value} title={l.hint}>
            <input
              type="radio"
              name={name}
              value={l.value}
              checked={level === l.value}
              onChange={() => setLevel(l.value)}
            />
            <span>{l.label}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

function AiOff() {
  return (
    <div className="empty-state">
      <p className="empty-title">No AI model is connected</p>
      <p>
        Highlights, notes, practice cards and the calculator all work without one. To turn on
        explanations and questions, connect a model in <a href="/settings">Settings</a>.
      </p>
    </div>
  );
}

function InsightsTab() {
  const { aiAvailable, aiProvider, explanations, explain, selectedId, blocks } = useStudy();
  const counts = Object.values(blocks).reduce<Record<string, number>>((acc, n) => {
    acc[n.type] = (acc[n.type] ?? 0) + 1;
    return acc;
  }, {});
  return (
    <div className="stack">
      <BlockInsight />
      {!selectedId && (
        <div className="insight-intro">
          <p className="empty-title">Understand any part of this document</p>
          <p className="hint">
            Choose <strong>Describe figure</strong> under a figure, or <strong>Details</strong>{" "}
            under an equation or table, to see what it shows, where the text mentions it, and
            where it came from.
          </p>
          {(counts.figure ?? 0) + (counts.table ?? 0) + (counts.equation ?? 0) > 0 && (
            <p className="hint">
              This document has {plural(counts.figure ?? 0, "figure")}, {plural(counts.table ?? 0, "table")}{" "}
              and {plural(counts.equation ?? 0, "equation")}.
            </p>
          )}
        </div>
      )}
      {!aiAvailable ? (
        explanations.length === 0 && <AiOff />
      ) : (
        <>
          <LevelPicker />
          <button type="button" className="button button-tinted" onClick={() => explain(null)}>
            Summarize the whole document
          </button>
          <p className="hint">
            Or choose “Explain simply” on any paragraph, or select words and press Explain. The
            text you choose is sent to {aiProvider ?? "the AI provider"}.
          </p>
        </>
      )}
      {explanations.length === 0 ? null : (
        <ol className="result-list">
          {explanations.map((x) => (
            <li key={x.key} className="result-card">
              <p className="result-source">
                {x.nodeId === null ? (
                  "Whole document"
                ) : (
                  <a href={`#${x.nodeId}`}>“{truncate(x.quote ?? passageText(x.nodeId), 90)}”</a>
                )}
                <span className="level-tag">
                  {READING_LEVELS.find((l) => l.value === x.level)?.label}
                </span>
              </p>
              {x.status === "loading" && <p className="loading">Thinking…</p>}
              {x.status === "error" && (
                <p className="error-text">
                  {x.error}{" "}
                  <button type="button" className="link-button" onClick={() => explain(x.nodeId, x.quote)}>
                    Try again
                  </button>
                </p>
              )}
              {x.result && (
                <>
                  {x.result.explanation.split(/\n{2,}/).map((para, i) => (
                    <p key={i} className="result-text">
                      {para}
                    </p>
                  ))}
                  {x.result.key_terms.length > 0 && (
                    <dl className="terms">
                      {x.result.key_terms.map((t) => (
                        <div key={t.term}>
                          <dt>{t.term}</dt>
                          <dd>{t.meaning}</dd>
                        </div>
                      ))}
                    </dl>
                  )}
                  <p className="ai-note">Written by AI ({x.model}). It can make mistakes.</p>
                </>
              )}
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

function plural(n: number, word: string): string {
  return `${n} ${word}${n === 1 ? "" : "s"}`;
}

function passageText(nodeId: string): string {
  if (typeof document === "undefined") return "";
  return document.querySelector(`[data-passage="${CSS.escape(nodeId)}"]`)?.textContent ?? "this passage";
}

function truncate(text: string, max: number): string {
  return text.length > max ? `${text.slice(0, max - 1).trimEnd()}…` : text;
}

// --- Chat ------------------------------------------------------------------------------

const SUGGESTIONS = [
  "What is this about, in one sentence?",
  "What is the main finding?",
  "Which words should I learn first?",
  "How did they find this out?",
];

function AskTab() {
  const { aiAvailable, chat, ask, asking, askFocus, setAskFocus, webSearchAvailable } = useStudy();
  const [question, setQuestion] = useState("");
  const [web, setWeb] = useState(false);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const logRef = useRef<HTMLOListElement>(null);

  useEffect(() => {
    logRef.current?.lastElementChild?.scrollIntoView({ block: "nearest" });
  }, [chat.length]);

  if (!aiAvailable) return <AiOff />;

  async function send(text: string) {
    const q = text.trim();
    if (!q || asking) return;
    setQuestion("");
    await ask(q, web);
    inputRef.current?.focus();
  }

  return (
    <div className="stack ask">
      <LevelPicker />
      {chat.length === 0 ? (
        <div className="suggestions">
          <p className="hint">Try asking:</p>
          {SUGGESTIONS.map((s) => (
            <button key={s} type="button" className="chip" onClick={() => void send(s)}>
              {s}
            </button>
          ))}
        </div>
      ) : (
        <ol ref={logRef} className="chat" aria-label="Conversation" aria-live="polite">
          {chat.map((m, i) => (
            <li key={i} className={`bubble bubble-${m.role}${m.error ? " bubble-error" : ""}`}>
              <span className="visually-hidden">{m.role === "user" ? "You: " : "AccessLayer: "}</span>
              {m.focus && <span className="bubble-focus">About “{truncate(m.focus, 60)}”</span>}
              {m.text.split(/\n{2,}/).map((p, j) => (
                <p key={j}>{p}</p>
              ))}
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
              {m.role === "assistant" && !m.error && (
                <span className="ai-note">Written by AI. It can make mistakes.</span>
              )}
            </li>
          ))}
          {asking && (
            <li className="bubble bubble-assistant loading" aria-label="Thinking">
              Thinking…
            </li>
          )}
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
              About:{" "}
              {askFocus.quote ? `“${truncate(askFocus.quote, 70)}”` : (
                <a href={`#${askFocus.nodeId}`}>the paragraph you chose</a>
              )}
            </span>
            <button
              type="button"
              className="icon-button"
              aria-label="Ask about the whole document instead"
              onClick={() => setAskFocus(null)}
            >
              ×
            </button>
          </p>
        )}
        <label htmlFor="ask-input" className="visually-hidden">
          Your question
        </label>
        <textarea
          id="ask-input"
          ref={inputRef}
          rows={2}
          value={question}
          placeholder="Ask anything about this document…"
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              void send(question);
            }
          }}
        />
        <div className="composer-row">
          {webSearchAvailable ? (
            <label className="toggle">
              <input type="checkbox" checked={web} onChange={(e) => setWeb(e.target.checked)} />
              <span>Search the web too</span>
            </label>
          ) : (
            <span />
          )}
          <button type="submit" className="button" aria-disabled={asking || !question.trim()}>
            Ask
          </button>
        </div>
      </form>
    </div>
  );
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
      <label htmlFor={textId} className="field-label">
        New note
      </label>
      <textarea
        id={textId}
        rows={3}
        value={text}
        placeholder="What stands out? A question to come back to?"
        onFocus={() => {
          if (!about) setAbout(sectionInView(sections) ?? "");
        }}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) void save();
        }}
      />
      <div className="note-composer-row">
        {sections.length > 0 && (
          <label htmlFor={aboutId} className="note-about">
            <span>About</span>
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
        <button type="submit" className="button button-small" aria-disabled={!text.trim() || saving}>
          Save note
        </button>
      </div>
    </form>
  );
}

function NotesTab() {
  const {
    annotations,
    editingId,
    setEditingId,
    updateNote,
    removeAnnotation,
    recolor,
    sections,
    sectionOf,
    draftCard,
  } = useStudy();
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<NoteFilter>("all");
  const filterName = useId();

  const sectionIndex = new Map(sections.map((sec, i) => [sec.id, i]));
  const sectionFor = (nodeId: string) =>
    sectionIndex.has(nodeId) ? nodeId : (sectionOf[nodeId] ?? "");
  const titleOf = (id: string) => sections.find((sec) => sec.id === id)?.title ?? "Before the first section";

  const q = query.trim().toLowerCase();
  const visible = annotations.filter((a) => {
    const isHighlight = a.end > a.start;
    if (filter === "highlights" && !isHighlight) return false;
    if (filter === "notes" && !a.note) return false;
    return !q || `${isHighlight ? a.quote : ""} ${a.note ?? ""}`.toLowerCase().includes(q);
  });
  const groups = new Map<string, typeof visible>();
  for (const a of visible) {
    const key = sectionFor(a.node_id);
    groups.set(key, [...(groups.get(key) ?? []), a]);
  }
  const ordered = [...groups.entries()].sort(
    ([x], [y]) => (sectionIndex.get(x) ?? -1) - (sectionIndex.get(y) ?? -1),
  );

  function exportMarkdown() {
    const parts = ["# My notes", ""];
    const all = new Map<string, typeof annotations>();
    for (const a of annotations) {
      const key = sectionFor(a.node_id);
      all.set(key, [...(all.get(key) ?? []), a]);
    }
    for (const [key, items] of [...all.entries()].sort(
      ([x], [y]) => (sectionIndex.get(x) ?? -1) - (sectionIndex.get(y) ?? -1),
    )) {
      parts.push(`## ${titleOf(key)}`, "");
      for (const a of items) {
        if (a.end > a.start) parts.push(`> ${a.quote.replace(/\n/g, " ")}`, "");
        if (a.note) parts.push(a.note, "");
      }
    }
    const blob = new Blob([parts.join("\n")], { type: "text/markdown" });
    const url = URL.createObjectURL(blob);
    const link = Object.assign(document.createElement("a"), { href: url, download: "notes.md" });
    link.click();
    URL.revokeObjectURL(url);
  }

  const highlightCount = annotations.filter((a) => a.end > a.start).length;
  const noteCount = annotations.filter((a) => a.note).length;

  return (
    <div className="stack notes">
      <NoteComposer />
      {annotations.length === 0 ? (
        <div className="empty-state">
          <p className="empty-title">Nothing saved yet</p>
          <p>
            Select words in the text to highlight them, or write a note above. Click a highlight
            to change its color or remove it.
          </p>
        </div>
      ) : (
        <>
          <div className="row-between">
            <p className="hint">
              {plural(highlightCount, "highlight")} and {plural(noteCount, "note")}, saved with this
              document.
            </p>
            <button type="button" className="link-button" onClick={exportMarkdown}>
              Export
            </button>
          </div>
          <div className="notes-tools">
            <label className="visually-hidden" htmlFor={`${filterName}-q`}>
              Search your notes
            </label>
            <input
              id={`${filterName}-q`}
              type="search"
              placeholder="Search your notes"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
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
          </div>
          {ordered.length === 0 && <p className="hint">Nothing matches.</p>}
          {ordered.map(([key, items]) => (
            <section key={key || "start"} className="notes-group" aria-label={titleOf(key)}>
              <h3 className="notes-section">
                {key ? <a href={`#${key}`}>{titleOf(key)}</a> : titleOf(key)}
              </h3>
              <ol className="notes-list">
                {items.map((a) => {
                  const isHighlight = a.end > a.start;
                  return (
                    <li key={a.id} className={`note-card${isHighlight ? "" : " note-pinned"}`} data-color={a.color}>
                      {isHighlight && (
                        <a href={`#${a.node_id}`} className="note-quote">
                          {truncate(a.quote, 220)}
                        </a>
                      )}
                      {editingId === a.id ? (
                        <NoteEditor
                          initial={a.note ?? ""}
                          onSave={async (text) => {
                            await updateNote(a.id, text);
                            setEditingId(null);
                          }}
                          onCancel={() => setEditingId(null)}
                        />
                      ) : (
                        a.note && <p className="note-text">{a.note}</p>
                      )}
                      <div className="note-actions">
                        {isHighlight && (
                          <div className="swatches small" role="group" aria-label="Color">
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
                        )}
                        {editingId !== a.id && (
                          <button type="button" className="link-button" onClick={() => setEditingId(a.id)}>
                            {a.note ? "Edit note" : "Add note"}
                          </button>
                        )}
                        <button
                          type="button"
                          className="link-button"
                          onClick={() =>
                            draftCard(
                              isHighlight
                                ? { answer: a.quote, nodeId: a.node_id }
                                : { question: a.note ?? "", nodeId: a.node_id },
                            )
                          }
                        >
                          Make a card
                        </button>
                        <button
                          type="button"
                          className="link-button danger"
                          onClick={() => void removeAnnotation(a.id)}
                        >
                          {isHighlight ? "Remove highlight" : "Delete note"}
                        </button>
                      </div>
                    </li>
                  );
                })}
              </ol>
            </section>
          ))}
        </>
      )}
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
        <button type="button" className="button button-plain" onClick={onCancel}>
          Cancel
        </button>
        <button type="submit" className="button">
          Save
        </button>
      </div>
    </form>
  );
}

// --- Icons ---------------------------------------------------------------------------------

function TabIcon({ tab }: { tab: PanelTab }) {
  const props = { size: 20, "aria-hidden": true as const };
  switch (tab) {
    case "insights":
      return <Lightbulb {...props} />;
    case "chat":
      return <MessageSquare {...props} />;
    case "notes":
      return <NotebookPen {...props} />;
    case "workspace":
      return <Calculator {...props} />;
  }
}
