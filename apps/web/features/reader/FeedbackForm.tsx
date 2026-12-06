"use client";

/**
 * Feedback on one transformed element (README section 18).
 *
 * Collapsed by default, so it does not add noise for people reading straight
 * through. The answer is stored with the element, and with the AI model
 * version when the element contains AI output.
 */

import { useId, useState } from "react";

import { ApiError, browser } from "@/lib/api";

const RATINGS = [
  { value: "useful", label: "Yes" },
  { value: "partially", label: "Partly" },
  { value: "not_useful", label: "No" },
] as const;

const PROBLEMS = [
  { value: "incorrect", label: "Something is incorrect" },
  { value: "missing_information", label: "Information is missing" },
  { value: "too_verbose", label: "Too long or wordy" },
  { value: "other", label: "Something else" },
] as const;

type Rating = (typeof RATINGS)[number]["value"];

export function FeedbackForm({
  documentId,
  nodeId,
  what,
}: {
  documentId: string;
  nodeId: string;
  what: string;
}) {
  const uid = useId();
  const [rating, setRating] = useState<Rating | null>(null);
  const [problems, setProblems] = useState<string[]>([]);
  const [comment, setComment] = useState("");
  const [status, setStatus] = useState<{ kind: "ok" | "error"; text: string } | null>(null);
  const [sending, setSending] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (sending) return;
    if (!rating) {
      setStatus({ kind: "error", text: "Choose Yes, Partly or No first." });
      return;
    }
    setSending(true);
    try {
      const result = await browser.feedback(documentId, {
        node_id: nodeId,
        rating,
        problems,
        comment: comment || undefined,
      });
      setStatus({ kind: "ok", text: result.message });
    } catch (err) {
      setStatus({
        kind: "error",
        text: err instanceof ApiError ? err.message : "Your feedback could not be sent.",
      });
    } finally {
      setSending(false);
    }
  }

  function toggleProblem(value: string, checked: boolean) {
    setProblems((current) => (checked ? [...current, value] : current.filter((p) => p !== value)));
  }

  return (
    <details className="feedback">
      <summary>
        Report a problem<span className="visually-hidden"> with this {what}</span>
      </summary>
      {status?.kind === "ok" ? (
        <p role="status">{status.text}</p>
      ) : (
        <form onSubmit={submit}>
          <fieldset>
            <legend>Was this {what} useful as presented here?</legend>
            {RATINGS.map((r) => (
              <div className="choice" key={r.value}>
                <input
                  type="radio"
                  id={`${uid}-${r.value}`}
                  name={`${uid}-rating`}
                  checked={rating === r.value}
                  onChange={() => setRating(r.value)}
                />
                <label htmlFor={`${uid}-${r.value}`}>{r.label}</label>
              </div>
            ))}
          </fieldset>
          {rating && rating !== "useful" && (
            <fieldset>
              <legend>What was wrong? (optional)</legend>
              {PROBLEMS.map((p) => (
                <div className="choice" key={p.value}>
                  <input
                    type="checkbox"
                    id={`${uid}-${p.value}`}
                    checked={problems.includes(p.value)}
                    onChange={(e) => toggleProblem(p.value, e.target.checked)}
                  />
                  <label htmlFor={`${uid}-${p.value}`}>{p.label}</label>
                </div>
              ))}
            </fieldset>
          )}
          <p>
            <label htmlFor={`${uid}-comment`}>Comment (optional)</label>
            <textarea
              id={`${uid}-comment`}
              value={comment}
              maxLength={2000}
              onChange={(e) => setComment(e.target.value)}
            />
          </p>
          <button type="submit" aria-disabled={sending}>
            {sending ? "Sending…" : "Send feedback"}
          </button>
          <p role="status" className={status ? "message message-error" : undefined}>
            {status?.text}
          </p>
        </form>
      )}
    </details>
  );
}
