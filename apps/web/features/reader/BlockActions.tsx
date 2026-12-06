"use client";

/**
 * The quiet row of actions under a figure, table or equation.
 * Shown as small text buttons, so the content stays the focus.
 */

import { useOptionalStudy } from "./StudyContext";

export function ExplainButton({ nodeId, label = "Explain simply" }: { nodeId: string; label?: string }) {
  const study = useOptionalStudy();
  if (!study?.aiAvailable) return null;
  const { explain } = study;
  return (
    // An empty node id means "the whole document".
    <button type="button" className="text-button" onClick={() => explain(nodeId || null)}>
      {label}
    </button>
  );
}

export function AskButton({ nodeId }: { nodeId: string }) {
  const study = useOptionalStudy();
  if (!study?.aiAvailable) return null;
  const { setAskFocus, openPanel } = study;
  return (
    <button
      type="button"
      className="text-button"
      onClick={() => {
        setAskFocus({ nodeId, quote: null });
        openPanel("ask");
      }}
    >
      Ask about it
    </button>
  );
}
