"use client";

/**
 * Every figure from your documents, with a search box that filters them as
 * you type (caption, number, words printed in the figure, description).
 *
 * When the words don't come back, "Find with AI" takes a description in
 * your own words ("the bar chart about sleep") and asks the model which
 * figures fit. Each match says why.
 */

import { ScanSearch, Search, Sparkles, X } from "lucide-react";
import Link from "next/link";
import { useId, useState } from "react";

import { ApiError, figureUrl, study } from "@/lib/api";

export type SearchableFigure = {
  id: string;
  label: string;
  caption: string | null;
  /** Everything searchable about it, lower-cased. */
  text: string;
};
export type FigureGroup = { documentId: string; title: string; figures: SearchableFigure[] };

type AiResult = { query: string; matches: { documentId: string; figure: SearchableFigure; why: string }[] };

export function FigureSearch({ groups, aiAvailable }: { groups: FigureGroup[]; aiAvailable: boolean }) {
  const [query, setQuery] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [ai, setAi] = useState<AiResult | null>(null);
  const inputId = useId();

  const tokens = query.toLowerCase().split(/\s+/).filter(Boolean);
  const filtered = groups
    .map((g) => ({
      ...g,
      figures: g.figures.filter((f) => tokens.every((t) => f.text.includes(t) || g.title.toLowerCase().includes(t))),
    }))
    .filter((g) => g.figures.length > 0);
  const total = groups.reduce((n, g) => n + g.figures.length, 0);
  const shown = filtered.reduce((n, g) => n + g.figures.length, 0);

  async function findWithAi() {
    const q = query.trim();
    if (q.length < 2 || busy) return;
    setBusy(true);
    setError(null);
    try {
      const res = await study.findFigures(q);
      const byKey = new Map(groups.flatMap((g) => g.figures.map((f) => [`${g.documentId}/${f.id}`, f] as const)));
      setAi({
        query: q,
        matches: res.matches.flatMap((m) => {
          const figure = byKey.get(`${m.document_id}/${m.figure_id}`);
          return figure ? [{ documentId: m.document_id, figure, why: m.why }] : [];
        }),
      });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <form
        role="search"
        aria-label="Search figures"
        className="figure-search"
        onSubmit={(e) => {
          e.preventDefault();
          if (shown === 0 && aiAvailable) void findWithAi();
        }}
      >
        <div className="figure-search-field">
          <Search size={18} aria-hidden="true" className="figure-search-icon" />
          <label htmlFor={inputId} className="visually-hidden">
            Search figures
          </label>
          <input
            id={inputId}
            type="search"
            value={query}
            autoComplete="off"
            placeholder={aiAvailable ? "Search figures, or describe one" : "Search figures"}
            onChange={(e) => {
              setQuery(e.target.value);
              setError(null);
            }}
          />
        </div>
        {aiAvailable && (
          <button
            type="button"
            className="button button-tinted ai-action"
            onClick={() => void findWithAi()}
            aria-disabled={busy || query.trim().length < 2}
          >
            <Sparkles size={16} aria-hidden="true" />
            {busy ? "Looking…" : "Find with AI"}
          </button>
        )}
      </form>
      <p className="hint figure-search-count" role="status">
        {tokens.length > 0 ? `${shown} of ${total} ${total === 1 ? "figure" : "figures"}` : ""}
      </p>
      {error && <p className="error-text">{error}</p>}

      {ai && (
        <section className="ai-matches" aria-labelledby="ai-matches-title">
          <div className="row-between">
            <h2 id="ai-matches-title" className="ai-action">
              <Sparkles size={16} aria-hidden="true" /> Best matches for “{ai.query}”
            </h2>
            <button type="button" className="icon-button" aria-label="Close AI matches" onClick={() => setAi(null)}>
              <X size={16} aria-hidden="true" />
            </button>
          </div>
          {ai.matches.length === 0 ? (
            <p className="hint">No figure fits that description.</p>
          ) : (
            <ul className="figure-grid" role="list">
              {ai.matches.map((m) => (
                <li key={`${m.documentId}/${m.figure.id}`}>
                  <Tile documentId={m.documentId} figure={m.figure} why={m.why} />
                </li>
              ))}
            </ul>
          )}
          <p className="ai-note">AI · can make mistakes</p>
        </section>
      )}

      {tokens.length > 0 && shown === 0 && !ai && (
        <p className="hint">
          No figure has those words.{aiAvailable ? " Try Find with AI." : ""}
        </p>
      )}

      {filtered.map((g) => (
        <section key={g.documentId} className="explorer-group" aria-labelledby={`g-${g.documentId}`}>
          <h2 id={`g-${g.documentId}`}>{g.title}</h2>
          <ul className="figure-grid" role="list">
            {g.figures.map((f) => (
              <li key={f.id}>
                <Tile documentId={g.documentId} figure={f} />
              </li>
            ))}
          </ul>
        </section>
      ))}
    </>
  );
}

function Tile({ documentId, figure, why }: { documentId: string; figure: SearchableFigure; why?: string }) {
  return (
    <Link href={`/documents/${documentId}/figures/${figure.id}`} className="figure-tile">
      <span className="figure-tile-image">
        <img src={figureUrl(documentId, figure.id)} alt="" loading="lazy" />
      </span>
      <span className="figure-tile-text">
        <span className="figure-label">{figure.label}</span>
        {why ? (
          <span className="figure-tile-why">{why}</span>
        ) : (
          figure.caption && <span className="figure-tile-caption">{figure.caption}</span>
        )}
      </span>
      <ScanSearch size={16} aria-hidden="true" className="figure-tile-icon" />
    </Link>
  );
}
