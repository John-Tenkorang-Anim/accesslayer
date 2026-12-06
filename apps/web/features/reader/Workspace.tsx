"use client";

/**
 * Workspace: where reading turns into understanding.
 *
 * Practice
 *   Question-and-answer cards about the document. You write them (from a
 *   highlight, a note, or from scratch), or, with a model connected, AI
 *   writes them from a section's text, each tied to the passage that answers
 *   it. Review shows one question at a time; "Got it" brings a card back
 *   later (tomorrow, then in 3, 7, 16, 35 days), "Again" brings it back soon.
 *   Kept in this browser, per document.
 *
 * Calculator
 *   A notebook that calculates: each line is worked out as you type, names
 *   carry from line to line ("share = 0.8"), "ans" is the line above, units
 *   convert ("5 km to mile"). A keypad enters symbols. Math is evaluated by
 *   mathjs (no JavaScript eval), loaded only when the calculator opens.
 */

import { ArrowRight, Check, RotateCcw, Sparkles } from "lucide-react";
import { useEffect, useId, useMemo, useRef, useState } from "react";

import { ApiError, study } from "@/lib/api";

import { type Card, type WorkspaceTool, useStudy } from "./StudyContext";

const TOOLS: { value: WorkspaceTool; label: string }[] = [
  { value: "practice", label: "Practice" },
  { value: "calculator", label: "Calculator" },
];

export function Workspace() {
  const { workspaceTool, setWorkspaceTool } = useStudy();
  const name = useId();
  return (
    <div className="stack workspace">
      <fieldset className="segmented segmented-radio tool-switch">
        <legend className="visually-hidden">Tool</legend>
        {TOOLS.map((t) => (
          <label key={t.value}>
            <input
              type="radio"
              name={name}
              value={t.value}
              checked={workspaceTool === t.value}
              onChange={() => setWorkspaceTool(t.value)}
            />
            <span>{t.label}</span>
          </label>
        ))}
      </fieldset>
      {workspaceTool === "practice" ? <Practice /> : <CalculatorTool />}
    </div>
  );
}

// --- Practice ------------------------------------------------------------------------------

function Practice() {
  const { cards } = useStudy();
  const [now, setNow] = useState(() => Date.now());
  const [reviewing, setReviewing] = useState(false);
  // Read the clock again whenever cards change (added, reviewed, deleted).
  useEffect(() => setNow(Date.now()), [cards]);
  const due = cards.filter((c) => c.due <= now);

  if (reviewing) {
    return (
      <Review
        cardIds={due.map((c) => c.id)}
        onDone={() => {
          setReviewing(false);
          setNow(Date.now());
        }}
      />
    );
  }

  return (
    <div className="stack">
      <div className="practice-hero">
        <p className="practice-count">
          {cards.length === 0 ? (
            "No cards yet"
          ) : (
            <>
              <strong>{due.length}</strong> to review
              <span> · {cards.length} {cards.length === 1 ? "card" : "cards"}</span>
            </>
          )}
        </p>
        <p className="hint">
          {cards.length === 0
            ? "Make a card from anything you read: select words and choose Card, or write one below."
            : due.length === 0
              ? `All caught up. ${nextDue(cards, now)}`
              : "A few minutes of recall now helps you remember this paper later."}
        </p>
        {due.length > 0 && (
          <button type="button" className="button" onClick={() => setReviewing(true)}>
            Review {due.length === 1 ? "1 card" : `${due.length} cards`}
            <ArrowRight size={16} aria-hidden="true" />
          </button>
        )}
      </div>
      <AiQuestions />
      <CardForm />
      {cards.length > 0 && <CardList now={now} />}
    </div>
  );
}

function nextDue(cards: Card[], now: number): string {
  const next = Math.min(...cards.map((c) => c.due));
  const days = Math.max(1, Math.round((next - now) / 86_400_000));
  return days === 1 ? "Next review tomorrow." : `Next review in ${days} days.`;
}

function Review({ cardIds, onDone }: { cardIds: string[]; onDone: () => void }) {
  const { cards, reviewCard } = useStudy();
  const [queue, setQueue] = useState(cardIds);
  const [revealed, setRevealed] = useState(false);
  const [remembered, setRemembered] = useState(0);
  const total = useRef(cardIds.length).current;
  const showRef = useRef<HTMLButtonElement>(null);
  const answerRef = useRef<HTMLDivElement>(null);
  const card = cards.find((c) => c.id === queue[0]);

  useEffect(() => {
    if (revealed) answerRef.current?.focus();
    else showRef.current?.focus();
  }, [revealed, queue]);

  if (!card) {
    return (
      <div className="review-done" role="status">
        <p className="empty-title">
          <Check size={18} aria-hidden="true" /> Done for now
        </p>
        <p>
          You remembered {remembered} of {total}. Cards you knew come back later; the others
          come back sooner.
        </p>
        <button type="button" className="button button-secondary" onClick={onDone}>
          Back to practice
        </button>
      </div>
    );
  }

  function answer(knew: boolean) {
    if (!card) return;
    reviewCard(card.id, knew);
    if (knew) setRemembered((n) => n + 1);
    // "Again" puts the card at the back of this session's queue.
    setQueue((q) => (knew ? q.slice(1) : [...q.slice(1), q[0]]));
    setRevealed(false);
  }

  return (
    <div className="review" aria-label="Review">
      <div className="row-between">
        <p className="hint">{queue.length} left</p>
        <button type="button" className="link-button" onClick={onDone}>
          Stop
        </button>
      </div>
      <div className="flashcard">
        <p className="flashcard-label">Question</p>
        <p className="flashcard-question">{card.question}</p>
        {revealed ? (
          <div ref={answerRef} tabIndex={-1} className="flashcard-answer">
            <p className="flashcard-label">Answer</p>
            <p>{card.answer}</p>
            <p className="flashcard-meta">
              {card.nodeId && <a href={`#${card.nodeId}`}>Find it in the text</a>}
              {card.by === "ai" && <span className="ai-note">Written by AI</span>}
            </p>
          </div>
        ) : (
          <button ref={showRef} type="button" className="button button-secondary" onClick={() => setRevealed(true)}>
            Show answer
          </button>
        )}
      </div>
      {revealed && (
        <div className="review-actions" role="group" aria-label="Did you know it?">
          <button type="button" className="button button-secondary" onClick={() => answer(false)}>
            <RotateCcw size={16} aria-hidden="true" />
            Again
          </button>
          <button type="button" className="button" onClick={() => answer(true)}>
            <Check size={16} aria-hidden="true" />
            Got it
          </button>
        </div>
      )}
    </div>
  );
}

function AiQuestions() {
  const { aiAvailable, sections, documentId, level, cards, addCards, announce } = useStudy();
  const [about, setAbout] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const id = useId();

  if (!aiAvailable) {
    return (
      <p className="hint">
        With a model connected in <a href="/settings">Settings</a>, AI can write questions from
        the text for you.
      </p>
    );
  }

  async function write() {
    setBusy(true);
    setError(null);
    announce("Writing questions…");
    try {
      const res = await study.practice(documentId, {
        level,
        count: 5,
        ...(about ? { node_id: about } : {}),
        avoid: cards.map((c) => c.question).slice(-40),
      });
      addCards(
        res.output.questions.map((q) => ({
          question: q.question,
          answer: q.answer,
          nodeId: q.passage_id,
          by: "ai" as const,
          model: res.model,
        })),
      );
    } catch (err) {
      const text = err instanceof ApiError ? err.message : "Something went wrong. Please try again.";
      setError(text);
      announce(text);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="ai-questions">
      <label htmlFor={id} className="field-label">
        <Sparkles size={14} aria-hidden="true" /> Questions from the text
      </label>
      <div className="ai-questions-row">
        <select id={id} value={about} onChange={(e) => setAbout(e.target.value)}>
          <option value="">The whole document</option>
          {sections.map((s) => (
            <option key={s.id} value={s.id}>
              {s.title.length > 50 ? `${s.title.slice(0, 49)}…` : s.title}
            </option>
          ))}
        </select>
        <button type="button" className="button button-secondary" onClick={() => void write()} aria-disabled={busy}>
          {busy ? "Writing…" : "Write 5"}
        </button>
      </div>
      {error && <p className="error-text">{error}</p>}
      <p className="hint">Each answer comes from a passage you can jump to. AI can make mistakes.</p>
    </div>
  );
}

function CardForm() {
  const { cardDraft, clearDraft, addCards } = useStudy();
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [nodeId, setNodeId] = useState<string | null>(null);
  const formRef = useRef<HTMLFormElement>(null);
  const questionRef = useRef<HTMLTextAreaElement>(null);
  const answerRef = useRef<HTMLTextAreaElement>(null);
  const qId = useId();
  const aId = useId();

  // A highlight, note or selection sent here becomes the start of a card.
  useEffect(() => {
    if (!cardDraft) return;
    setQuestion(cardDraft.question ?? "");
    setAnswer(cardDraft.answer ?? "");
    setNodeId(cardDraft.nodeId ?? null);
    clearDraft();
    formRef.current?.scrollIntoView({ block: "nearest" });
    (cardDraft.question ? answerRef : questionRef).current?.focus();
  }, [cardDraft, clearDraft]);

  return (
    <form
      ref={formRef}
      className="card-form"
      onSubmit={(e) => {
        e.preventDefault();
        if (!question.trim() || !answer.trim()) return;
        addCards([{ question: question.trim(), answer: answer.trim(), nodeId, by: "you" }]);
        setQuestion("");
        setAnswer("");
        setNodeId(null);
        questionRef.current?.focus();
      }}
    >
      <p className="field-label">Make a card</p>
      <label htmlFor={qId} className="visually-hidden">
        Question
      </label>
      <textarea
        id={qId}
        ref={questionRef}
        rows={2}
        value={question}
        placeholder="Question, e.g. What does the method optimize?"
        onChange={(e) => setQuestion(e.target.value)}
      />
      <label htmlFor={aId} className="visually-hidden">
        Answer
      </label>
      <textarea
        id={aId}
        ref={answerRef}
        rows={3}
        value={answer}
        placeholder="Answer"
        onChange={(e) => setAnswer(e.target.value)}
      />
      <div className="row-between">
        <span className="hint">{nodeId ? "Linked to the passage it came from." : ""}</span>
        <button type="submit" className="button button-small" aria-disabled={!question.trim() || !answer.trim()}>
          Add card
        </button>
      </div>
    </form>
  );
}

function CardList({ now }: { now: number }) {
  const { cards, deleteCard } = useStudy();
  return (
    <details className="card-list">
      <summary>All cards ({cards.length})</summary>
      <ol>
        {cards.map((c) => (
          <li key={c.id}>
            <p className="card-q">{c.question}</p>
            <p className="card-a">{c.answer}</p>
            <p className="card-meta">
              <span>{c.due <= now ? "Due now" : `Next ${when(c.due - now)}`}</span>
              {c.by === "ai" && <span>Written by AI</span>}
              {c.nodeId && <a href={`#${c.nodeId}`}>In the text</a>}
              <button type="button" className="link-button danger" onClick={() => deleteCard(c.id)}>
                Delete
              </button>
            </p>
          </li>
        ))}
      </ol>
    </details>
  );
}

function when(ms: number): string {
  const days = Math.round(ms / 86_400_000);
  return days <= 1 ? "tomorrow" : `in ${days} days`;
}

// --- Calculator ------------------------------------------------------------------------------

type MathModule = typeof import("mathjs");
type Result = { input: string; output: string; error: boolean } | null;

const EXAMPLE = `# Lines starting with # are notes
people = 16442
share = 0.8
people * share
ans / 2
mean(2.4, 1.9, 0.7)
5 km to mile`;

/** Keypad: what it shows, what it types, and what a screen reader calls it. */
const KEYS: { show: string; type: string; name?: string; wide?: boolean }[] = [
  { show: "7", type: "7" }, { show: "8", type: "8" }, { show: "9", type: "9" },
  { show: "÷", type: " / ", name: "divide" }, { show: "(", type: "(", name: "open bracket" },
  { show: ")", type: ")", name: "close bracket" },
  { show: "4", type: "4" }, { show: "5", type: "5" }, { show: "6", type: "6" },
  { show: "×", type: " * ", name: "times" }, { show: "^", type: "^", name: "power" },
  { show: "√", type: "sqrt(", name: "square root" },
  { show: "1", type: "1" }, { show: "2", type: "2" }, { show: "3", type: "3" },
  { show: "−", type: " - ", name: "minus" }, { show: "π", type: "pi", name: "pi" },
  { show: "e", type: "e", name: "e" },
  { show: "0", type: "0" }, { show: ".", type: ".", name: "point" }, { show: ",", type: ", ", name: "comma" },
  { show: "+", type: " + ", name: "plus" }, { show: "%", type: "%", name: "percent" },
  { show: "ans", type: "ans", name: "ans (previous answer)" },
];
const FUNCTIONS = ["sin", "cos", "tan", "log10", "log", "exp", "abs", "mean", "median", "std"];

function CalculatorTool() {
  const { workspace, setWorkspace } = useStudy();
  const [math, setMath] = useState<MathModule | null>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const inputId = useId();
  const resultsId = useId();

  useEffect(() => {
    let alive = true;
    void import("mathjs").then((m) => alive && setMath(m));
    return () => {
      alive = false;
    };
  }, []);

  const results = useMemo(() => (math ? evaluate(math, workspace) : []), [math, workspace]);
  const last = [...results].reverse().find((r) => r && !r.error) ?? null;

  /** Type at the cursor, then give the cursor back to the notebook. */
  function insert(text: string) {
    const el = inputRef.current;
    if (!el) return;
    const start = el.selectionStart ?? workspace.length;
    const end = el.selectionEnd ?? workspace.length;
    const next = workspace.slice(0, start) + text + workspace.slice(end);
    setWorkspace(next);
    requestAnimationFrame(() => {
      el.focus();
      const at = start + text.length;
      el.setSelectionRange(at, at);
    });
  }

  return (
    <div className="stack calculator">
      <output className="calc-display" htmlFor={inputId} aria-live="polite">
        <span className="calc-display-label">{last ? last.input : "Result"}</span>
        <span className="calc-display-value">{last ? last.output : "0"}</span>
      </output>
      <div className="calc">
        <label htmlFor={inputId} className="visually-hidden">
          Calculator lines
        </label>
        <textarea
          id={inputId}
          ref={inputRef}
          className="calc-input"
          value={workspace}
          spellCheck={false}
          placeholder={EXAMPLE}
          aria-describedby={resultsId}
          onChange={(e) => setWorkspace(e.target.value)}
          wrap="off"
          rows={Math.max(6, workspace.split("\n").length + 1)}
        />
        {/* One row per line, so each answer sits beside its line. */}
        <ol id={resultsId} className="calc-results" aria-label="Results">
          {results.map((r, line) => (
            <li
              key={line}
              className={r?.error ? "calc-error" : undefined}
              title={r && !r.error ? r.output : undefined}
            >
              {r && (
                <>
                  <span className="visually-hidden">
                    Line {line + 1}, {r.input}:{" "}
                  </span>
                  {r.error ? "?" : r.output}
                  {r.error && <span className="visually-hidden"> ({r.output})</span>}
                </>
              )}
            </li>
          ))}
        </ol>
      </div>
      <div className="keypad" role="group" aria-label="Keypad">
        {KEYS.map((k) => (
          <button
            key={k.show}
            type="button"
            className="key"
            aria-label={k.name}
            onClick={() => insert(k.type)}
          >
            {k.show}
          </button>
        ))}
        <button type="button" className="key key-wide" onClick={() => insert("\n")}>
          New line
        </button>
        <button
          type="button"
          className="key key-wide"
          onClick={() => {
            setWorkspace("");
            inputRef.current?.focus();
          }}
        >
          Clear
        </button>
      </div>
      <div className="functions" role="group" aria-label="Functions">
        {FUNCTIONS.map((f) => (
          <button key={f} type="button" className="chip" onClick={() => insert(`${f}(`)}>
            {f}
          </button>
        ))}
      </div>
      <p className="hint">
        Each line is worked out as you type. Name a value (<code>share = 0.8</code>) to use it
        below; <code>ans</code> is the line above; <code>log</code> is the natural log. Start a
        line with # for a note.
      </p>
      {!workspace && (
        <button type="button" className="button button-secondary" onClick={() => setWorkspace(EXAMPLE)}>
          Show me an example
        </button>
      )}
    </div>
  );
}

function evaluate(math: MathModule, text: string): Result[] {
  const scope = new Map<string, unknown>();
  return text.split("\n").map((raw) => {
    const input = raw.trim();
    if (!input || input.startsWith("#")) return null;
    try {
      const value = math.evaluate(input, scope);
      if (value === undefined || typeof value === "function") return null;
      scope.set("ans", value);
      return { input, output: math.format(value, { precision: 8 }), error: false };
    } catch (err) {
      const reason = err instanceof Error ? err.message.replace(/\s*\(char \d+\)$/, "") : "";
      return { input, output: reason || "Can’t calculate this line", error: true };
    }
  });
}
