"use client";

/**
 * Actions under a figure, table or equation.
 */

import { Info, Sparkles } from "lucide-react";

import { useOptionalStudy } from "./StudyContext";

export function ExplainButton({ nodeId, label = "Explain simply" }: { nodeId: string; label?: string }) {
  const study = useOptionalStudy();
  if (!study?.aiAvailable) return null;
  const { explain } = study;
  return (
    // An empty node id means "the whole document".
    <button type="button" className="text-button ai-action" onClick={() => explain(nodeId || null)}>
      <Sparkles size={14} aria-hidden="true" />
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
      className="text-button ai-action"
      onClick={() => {
        setAskFocus({ nodeId, quote: null });
        openPanel("ai");
      }}
    >
      <Sparkles size={14} aria-hidden="true" />
      Ask about it
    </button>
  );
}

/**
 * Show this block in the Insights panel ("Describe figure", "Details").
 * Pressed while its block is the one shown.
 */
export function InsightButton({ nodeId, label }: { nodeId: string; label: string }) {
  const study = useOptionalStudy();
  if (!study) return null;
  const pressed = study.selectedId === nodeId && study.tab === "ai";
  const Icon = label.startsWith("Describe") ? Sparkles : Info;
  return (
    <button
      type="button"
      className="tool-button insight-button"
      aria-pressed={pressed}
      aria-controls="study-panel"
      onClick={() => study.select(pressed ? null : nodeId)}
    >
      <Icon size={16} aria-hidden="true" />
      {label}
    </button>
  );
}
