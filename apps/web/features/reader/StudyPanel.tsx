"use client";

/**
 * The study panel: Explain, Ask, Notes and Workspace.
 *
 * On wide screens it sits beside the text; on smaller screens it slides over
 * the page as a sheet. A dock at the bottom of the screen opens each tab.
 * Tabs follow the WAI-ARIA tabs pattern (arrow keys move between tabs).
 */

import { useEffect, useId, useRef, useState } from "react";

import { READING_LEVELS, type HighlightColor } from "@/lib/api";

import { type PanelTab, useStudy } from "./StudyContext";
import { Workspace } from "./Workspace";

const TABS: { key: PanelTab; label: string }[] = [
  { key: "explain", label: "Explain" },
  { key: "ask", label: "Ask" },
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

  // Bring the panel into view and focus the active tab when it opens.
  useEffect(() => {
    if (panelOpen) tabRefs.current[tab]?.focus({ preventScroll: true });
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
      <aside
        ref={panelRef}
        className="study-panel"
        data-open={panelOpen}
        aria-label="Study panel"
        hidden={!panelOpen}
      >
        <div className="panel-header">
          <div className="segmented" role="tablist" aria-label="Study tools">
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
            onClick={closePanel}
          >
            <svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true">
              <path d="M5 5l10 10M15 5L5 15" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
            </svg>
          </button>
        </div>
        <div
          id={`${baseId}-panel`}
          role="tabpanel"
          aria-labelledby={`${baseId}-tab-${tab}`}
          className="panel-body"
        >
          {tab === "explain" && <ExplainTab />}
          {tab === "ask" && <AskTab />}
          {tab === "notes" && <NotesTab />}
          {tab === "workspace" && <Workspace />}
        </div>
      </aside>
    </>
  );
}

// --- Explain -------------------------------------------------------------------------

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
      <p className="empty-title">AI help is off on this server</p>
      <p>
        Highlights, notes and the workspace still work. To turn on explanations and questions,
        the person running AccessLayer sets <code>ACCESSLAYER_MODEL_PROVIDER=anthropic</code>.
      </p>
    </div>
  );
}

function ExplainTab() {
  const { aiAvailable, aiProvider, explanations, explain } = useStudy();
  if (!aiAvailable) return <AiOff />;
  return (
    <div className="stack">
      <LevelPicker />
      <button type="button" className="button button-tinted" onClick={() => explain(null)}>
        Summarize the whole document
      </button>
      <p className="hint">
        Or choose “Explain simply” on any paragraph, or select words and press Explain. The
        text you choose is sent to {aiProvider ?? "the AI provider"}.
      </p>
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

function passageText(nodeId: string): string {
  if (typeof document === "undefined") return "";
  return document.querySelector(`[data-passage="${CSS.escape(nodeId)}"]`)?.textContent ?? "this passage";
}

function truncate(text: string, max: number): string {
  return text.length > max ? `${text.slice(0, max - 1).trimEnd()}…` : text;
}

// --- Ask -------------------------------------------------------------------------------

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

function NotesTab() {
  const { annotations, editingId, setEditingId, updateNote, removeAnnotation, recolor } =
    useStudy();

  if (annotations.length === 0) {
    return (
      <div className="empty-state">
        <p className="empty-title">No highlights or notes yet</p>
        <p>
          Select any words to highlight them or add a note. You can also use the{" "}
          <span aria-hidden="true">•••</span> button beside a paragraph.
        </p>
      </div>
    );
  }

  function exportMarkdown() {
    const lines = annotations.map(
      (a) => `> ${a.quote.replace(/\n/g, " ")}\n${a.note ? `\n${a.note}\n` : ""}`,
    );
    const blob = new Blob([`# My notes\n\n${lines.join("\n")}`], { type: "text/markdown" });
    const url = URL.createObjectURL(blob);
    const link = Object.assign(document.createElement("a"), { href: url, download: "notes.md" });
    link.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="stack">
      <div className="row-between">
        <p className="hint">
          {annotations.length} {annotations.length === 1 ? "highlight" : "highlights"}, saved with
          this document.
        </p>
        <button type="button" className="link-button" onClick={exportMarkdown}>
          Export
        </button>
      </div>
      <ol className="notes-list">
        {annotations.map((a) => (
          <li key={a.id} className="note-card" data-color={a.color}>
            <a href={`#${a.node_id}`} className="note-quote">
              {truncate(a.quote, 220)}
            </a>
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
              {editingId !== a.id && (
                <button type="button" className="link-button" onClick={() => setEditingId(a.id)}>
                  {a.note ? "Edit note" : "Add note"}
                </button>
              )}
              <button
                type="button"
                className="link-button danger"
                onClick={() => void removeAnnotation(a.id)}
              >
                Remove
              </button>
            </div>
          </li>
        ))}
      </ol>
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
  const common = {
    viewBox: "0 0 24 24",
    width: 22,
    height: 22,
    fill: "none",
    stroke: "currentColor",
    strokeWidth: 1.7,
    strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const,
    "aria-hidden": true,
  };
  switch (tab) {
    case "explain":
      return (
        <svg {...common}>
          <path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-3.6 10.8c.6.5 1 1.2 1 2V16h5.2v-.2c0-.8.4-1.5 1-2A6 6 0 0 0 12 3z" />
        </svg>
      );
    case "ask":
      return (
        <svg {...common}>
          <path d="M4 5.5A2.5 2.5 0 0 1 6.5 3h11A2.5 2.5 0 0 1 20 5.5v8a2.5 2.5 0 0 1-2.5 2.5H10l-4.5 4v-4A2.5 2.5 0 0 1 4 13.5z" />
        </svg>
      );
    case "notes":
      return (
        <svg {...common}>
          <path d="M5 3.5h10l4 4V20.5H5zM15 3.5v4h4M8 12h8M8 15.5h5" />
        </svg>
      );
    case "workspace":
      return (
        <svg {...common}>
          <rect x="5" y="3" width="14" height="18" rx="2.5" />
          <path d="M8 7h8M8.5 11h.01M12 11h.01M15.5 11h.01M8.5 14.5h.01M12 14.5h.01M15.5 14.5h.01M8.5 18h.01M12 18h3.5" />
        </svg>
      );
  }
}
