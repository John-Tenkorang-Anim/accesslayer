"use client";

/**
 * A code listing you can work with, like a notebook cell.
 *
 * The code is shown in an editor: change it, add lines, run it (R, Python
 * and JavaScript run in the browser) and see what happens. Edits are a copy,
 * kept in this browser; the listing says when it differs from the document,
 * shows the changes, and "Restore original" puts the document's code back
 * (one undoable step). The document itself never changes.
 *
 * Before the page is interactive (or without JavaScript) the listing is
 * plain preformatted text.
 */

import { Play, RotateCcw, RotateCw } from "lucide-react";
import { createContext, useContext, useEffect, useId, useRef, useState } from "react";

import { codeEdits, setCodeEdit, useCodeEdits } from "@/lib/codeEdits";
import { diffSummary, diffText, lineDiff } from "@/lib/diff";
import type { CodeNode } from "@/lib/ir";

import { AskButton, ExplainButton } from "../BlockActions";
import { BlockMore } from "../BlockMore";
import { CopyButton } from "../CopyButton";
import { useOptionalStudy } from "../StudyContext";
import { CodeEditor, type CodeEditorHandle } from "./CodeEditor";
import {
  FIRST_RUN_NOTE,
  LANGUAGE_NAMES,
  RUNNABLE,
  type RunResult,
  isReady,
  needsEarlierCode,
  restart,
  run,
} from "./runtime";

type Listing = Pick<CodeNode, "id" | "language" | "role" | "text">;

const ListingsContext = createContext<Listing[]>([]);

/** Every listing in the document, so one can run the code above it first. */
export function CodeListings({ listings, children }: { listings: Listing[]; children: React.ReactNode }) {
  return <ListingsContext.Provider value={listings}>{children}</ListingsContext.Provider>;
}

export function CodeBlock({ node, documentId }: { node: CodeNode; documentId: string }) {
  const listings = useContext(ListingsContext);
  const study = useOptionalStudy();
  const edits = useCodeEdits(documentId);
  const editor = useRef<CodeEditorHandle>(null);
  const hintId = useId();
  const [mounted, setMounted] = useState(false);
  const [showChanges, setShowChanges] = useState(false);
  const [running, setRunning] = useState(false);
  const [status, setStatus] = useState("");
  const [result, setResult] = useState<RunResult | null>(null);

  useEffect(() => setMounted(true), []);

  const text = edits[node.id] ?? node.text;
  const edited = text !== node.text;
  const language = node.language;
  const name = (language && LANGUAGE_NAMES[language]) || "Code";
  const runnable = language !== null && RUNNABLE.has(language);
  const lineCount = text.split("\n").length;
  const code = listings.filter((l) => l.role === "code");
  const position = code.findIndex((l) => l.id === node.id);
  const above = code.slice(0, Math.max(0, position)).filter((l) => l.language === language);
  const label = `${name} code${position >= 0 ? `, listing ${position + 1}` : ""}`;

  const execute = async (withAbove: boolean) => {
    if (!language || running) return;
    setRunning(true);
    setResult(null);
    const first = !isReady(language);
    const say = (message: string) =>
      setStatus(first && FIRST_RUN_NOTE[language] ? `${message} ${FIRST_RUN_NOTE[language]}` : message);
    const started = performance.now();
    try {
      if (withAbove) {
        const saved = codeEdits(documentId);
        for (const [i, listing] of above.entries()) {
          say(`Running listing ${i + 1} of ${above.length + 1}…`);
          const earlier = await run(language, saved[listing.id] ?? listing.text, say);
          if (earlier.error) {
            setResult({
              ...earlier,
              items: [],
              error: `A listing above this one stopped with an error, so this one was not run:\n${earlier.error}`,
            });
            setStatus("Stopped with an error.");
            return;
          }
        }
      }
      const outcome = await run(language, text, say);
      setResult(outcome);
      const seconds = ((performance.now() - started) / 1000).toFixed(1);
      setStatus(outcome.error ? "Finished with an error." : `Finished in ${seconds} s.`);
    } catch (err) {
      setResult({ items: [], images: [], error: err instanceof Error ? err.message : String(err) });
      setStatus(`${name} could not be started. Check your internet connection and try again.`);
    } finally {
      setRunning(false);
    }
  };

  const restore = () => {
    if (editor.current) editor.current.replace(node.text);
    else setCodeEdit(documentId, node.id, null);
    setShowChanges(false);
    study?.announce("Restored the document’s code. Undo in the editor brings your version back.");
  };

  const diff = edited ? lineDiff(node.text, text) : [];

  const askAboutChange = () => {
    if (!study) return;
    const quote = `Original code and my edited version (as a diff):\n${diffText(diff)}`.slice(0, 3_900);
    study.openPanel("chat");
    void study.ask(
      "I changed this code. What does my change do, and how would the result differ from the original?",
      false,
      { nodeId: node.id, quote },
    );
  };

  return (
    <section id={node.id} className="code-block" aria-label={`${label}, ${lineCount} lines`}>
      <div className="code-head">
        <span className="code-title">
          {name}
          <span className="code-meta">
            {" "}
            · {lineCount} {lineCount === 1 ? "line" : "lines"}
          </span>
        </span>
        {edited && <span className="code-badge">Edited</span>}
        <div className="code-tools">
          {edited && (
            <>
              <button
                type="button"
                className="tool-button"
                aria-expanded={showChanges}
                onClick={() => setShowChanges((v) => !v)}
              >
                Changes
              </button>
              <button type="button" className="tool-button" onClick={restore}>
                <RotateCcw size={15} aria-hidden="true" />
                Restore original
              </button>
            </>
          )}
          {runnable && (
            <button
              type="button"
              className="button button-small code-run"
              onClick={() => void execute(false)}
              disabled={running}
              aria-describedby={hintId}
            >
              <Play size={14} aria-hidden="true" />
              {running ? "Running…" : "Run"}
            </button>
          )}
        </div>
      </div>

      <p id={hintId} className="visually-hidden">
        An editable copy: your changes stay in this browser and the document keeps its original.
        {runnable ? " Press Command or Control and Enter to run." : ""}
      </p>
      {mounted ? (
        <CodeEditor
          ref={editor}
          value={text}
          language={language}
          label={`${label}, editable`}
          describedBy={hintId}
          onChange={(next) => setCodeEdit(documentId, node.id, next === node.text ? null : next)}
          onRun={runnable ? () => void execute(false) : undefined}
        />
      ) : (
        <pre className="code-static">
          <code>{text}</code>
        </pre>
      )}

      {edited && showChanges && (
        <div className="code-diff">
          <p className="code-diff-summary">{diffSummary(diff)} compared with the document.</p>
          <ol>
            {diff.map((line, i) =>
              line.kind === "same" ? null : (
                <li key={i} className={`diff-${line.kind}`}>
                  <span className="visually-hidden">{line.kind === "added" ? "Added: " : "Removed: "}</span>
                  <span aria-hidden="true">{line.kind === "added" ? "+" : "−"}</span>
                  <code>{line.text || " "}</code>
                </li>
              ),
            )}
          </ol>
        </div>
      )}

      <p className="code-status" aria-live="polite">
        {status}
      </p>

      {result && (
        <div className="code-result">
          <div className="code-result-head">
            <span>Result</span>
            <button type="button" className="text-button" onClick={() => { setResult(null); setStatus(""); }}>
              Clear
            </button>
          </div>
          {result.items.length > 0 && (
            <pre className="code-result-text" tabIndex={0} aria-label="Printed by the code">
              {result.items.map((item, i) => (
                <span key={i} className={item.kind === "err" ? "code-stderr" : undefined}>
                  {item.text.endsWith("\n") ? item.text : `${item.text}\n`}
                </span>
              ))}
            </pre>
          )}
          {result.images.map((src, i) => (
            // eslint-disable-next-line @next/next/no-img-element
            <img key={i} className="code-plot" src={src} alt={`Plot ${i + 1} drawn by this code`} />
          ))}
          {result.error && (
            <div className="code-error">
              <pre>{result.error}</pre>
              {needsEarlierCode(result.error) && above.length > 0 && (
                <p>
                  This code may use names defined in the listings above it.{" "}
                  <button type="button" className="text-button" onClick={() => void execute(true)}>
                    Run the code above first, then this
                  </button>
                </p>
              )}
            </div>
          )}
          {!result.error && result.items.length === 0 && result.images.length === 0 && (
            <p className="hint">The code ran without printing anything.</p>
          )}
        </div>
      )}

      <div className="code-actions">
        <CopyButton text={text} label="Copy code" />
        {edited && study?.aiAvailable && (
          <button type="button" className="text-button" onClick={askAboutChange}>
            What does my change do?
          </button>
        )}
        <BlockMore label={label}>
          <ExplainButton nodeId={node.id} label="Explain this code" />
          <AskButton nodeId={node.id} />
          {runnable && (
            <button
              type="button"
              className="text-button"
              onClick={() => {
                void restart(language).then(() => study?.announce(`${name} was restarted.`));
                setResult(null);
                setStatus("");
              }}
            >
              <RotateCw size={14} aria-hidden="true" /> Restart {name}
            </button>
          )}
        </BlockMore>
      </div>
    </section>
  );
}
