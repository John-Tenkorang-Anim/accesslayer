"use client";

/**
 * Live conversion status.
 *
 * Shows the pipeline's real stages, never a made-up percentage. Stage changes
 * are announced politely to screen readers. When the document is ready, we
 * announce it and offer a link, rather than swapping the page out from under
 * the reader.
 */

import { useEffect, useRef, useState } from "react";

import { DeleteButton } from "@/components/DeleteButton";
import { ApiError, type DocumentDetail, type Stage, browser } from "@/lib/api";

const POLL_MS = 1500;

const STAGE_STATE_TEXT: Record<Stage["state"], string> = {
  done: "done",
  current: "in progress",
  pending: "not started",
  skipped: "not needed",
  stopped: "stopped here",
};

const STAGE_ICON: Record<Stage["state"], string> = {
  done: "✓",
  current: "",
  pending: "",
  skipped: "–",
  stopped: "!",
};

export function ProcessingStatus({ initial }: { initial: DocumentDetail }) {
  const [detail, setDetail] = useState(initial);
  const [announcement, setAnnouncement] = useState("");
  const [networkError, setNetworkError] = useState("");
  const [retrying, setRetrying] = useState(false);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const lastAnnounced = useRef("");

  const finished = detail.status === "READY" || detail.status === "FAILED";

  useEffect(() => {
    headingRef.current?.focus();
  }, []);

  useEffect(() => {
    if (finished) return;
    const timer = setInterval(async () => {
      try {
        setDetail(await browser.document(detail.id));
        setNetworkError("");
      } catch (err) {
        setNetworkError(err instanceof ApiError ? err.message : "Lost connection. Retrying…");
      }
    }, POLL_MS);
    return () => clearInterval(timer);
  }, [detail.id, finished]);

  // Announce the current stage, readiness or failure, once each.
  useEffect(() => {
    const current = detail.stages.find((s) => s.state === "current");
    let message = "";
    if (detail.status === "READY") message = "Your document is ready.";
    else if (detail.status === "FAILED") message = "The conversion stopped.";
    else if (current) message = `${current.label}…`;
    if (message && message !== lastAnnounced.current) {
      lastAnnounced.current = message;
      setAnnouncement(message);
    }
  }, [detail]);

  async function retry() {
    if (retrying) return;
    setRetrying(true);
    try {
      setDetail(await browser.retry(detail.id));
    } catch (err) {
      setNetworkError(err instanceof ApiError ? err.message : "Could not retry.");
    } finally {
      setRetrying(false);
    }
  }

  const name = detail.title || detail.filename;

  return (
    <main id="main" className="page-main narrow" tabIndex={-1}>
      <p className="eyebrow">Processing</p>
      <h1 ref={headingRef} tabIndex={-1}>
        {detail.status === "READY" ? "Ready: " : detail.status === "FAILED" ? "" : "Converting "}
        “{name}”
      </h1>

      {!finished && (
        <p className="lead">
          This usually takes under a minute. You can leave this page; the conversion keeps going
          and the document will be in your list.
        </p>
      )}

      {detail.status === "READY" && (
        <div className="message message-success">
          <p className="message-title">Your document is ready.</p>
          <p>
            <a className="button" href={`/documents/${detail.id}`}>
              Open the document
            </a>
          </p>
        </div>
      )}

      {detail.error && detail.status === "FAILED" && (
        <div className="message message-error" role="alert">
          <p className="message-title">We couldn’t convert this document.</p>
          <p>{detail.error.message}</p>
          <p className="upload-actions">
            {detail.error.retryable && (
              <button type="button" onClick={retry} aria-disabled={retrying}>
                {retrying ? "Starting again…" : "Try again"}
              </button>
            )}
            <a className="button button-outline" href="/workspace#upload">
              Upload a different file
            </a>
            <DeleteButton documentId={detail.id} name={name} redirectTo="/workspace" />
          </p>
        </div>
      )}

      {detail.error?.will_retry && (
        <div className="message message-warning">
          <p>
            Something went wrong on the last attempt. AccessLayer will try again automatically
            (attempt {detail.attempts + 1}).
          </p>
        </div>
      )}

      <h2 className="visually-hidden">Progress</h2>
      <ol className="stages">
        {/* Steps a document didn't need (e.g. reading scanned pages) are left out. */}
        {detail.stages.filter((stage) => stage.state !== "skipped").map((stage) => (
          <li key={stage.key} data-state={stage.state}>
            <span className="stage-icon" aria-hidden="true">
              {STAGE_ICON[stage.state]}
            </span>
            <span>
              {stage.label}
              <span className="visually-hidden">: {STAGE_STATE_TEXT[stage.state]}</span>
              {stage.state === "stopped" && (
                <span aria-hidden="true" className="hint">
                  {" "}
                  ({STAGE_STATE_TEXT[stage.state]})
                </span>
              )}
            </span>
          </li>
        ))}
      </ol>

      {networkError && <p className="message message-warning">{networkError}</p>}
      <p role="status" aria-live="polite" className="visually-hidden">
        {announcement}
      </p>
    </main>
  );
}
