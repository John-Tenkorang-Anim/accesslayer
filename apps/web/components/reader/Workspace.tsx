"use client";

/**
 * Workspace: a scratchpad that calculates.
 *
 * Each line is worked out as you type, like a notebook with a calculator in
 * the margin. Variables carry from line to line, so you can redo a paper's
 * numbers ("share = 0.8 * 16442"), try "what if" changes, and convert units.
 * Lines starting with # are notes. Saved in this browser, per document.
 *
 * Math is evaluated by mathjs (no JavaScript eval), loaded only when the
 * workspace is opened.
 */

import { useEffect, useId, useMemo, useState } from "react";

import { useStudy } from "./StudyContext";

type MathModule = typeof import("mathjs");
type Result = { input: string; output: string; error: boolean } | null;

const EXAMPLE = `# Edit any line
people = 16442
share = 0.8
people * share
mean(2.4, 1.9, 0.7)
5 km to mile`;

export function Workspace() {
  const { workspace, setWorkspace } = useStudy();
  const [math, setMath] = useState<MathModule | null>(null);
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

  return (
    <div className="stack workspace">
      <p className="hint">
        Work things out as you read. Each line is calculated; names you set (like{" "}
        <code>people = 16442</code>) can be used below. Start a line with # for a note.
      </p>
      <div className="calc">
        <label htmlFor={inputId} className="visually-hidden">
          Workspace
        </label>
        <textarea
          id={inputId}
          className="calc-input"
          value={workspace}
          spellCheck={false}
          placeholder={EXAMPLE}
          aria-describedby={resultsId}
          onChange={(e) => setWorkspace(e.target.value)}
          wrap="off"
          rows={Math.max(8, workspace.split("\n").length + 1)}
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
      {!workspace && (
        <button type="button" className="button button-tinted" onClick={() => setWorkspace(EXAMPLE)}>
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
      return { input, output: math.format(value, { precision: 8 }), error: false };
    } catch (err) {
      const reason = err instanceof Error ? err.message.replace(/\s*\(char \d+\)$/, "") : "";
      return { input, output: reason || "Can’t calculate this line", error: true };
    }
  });
}
