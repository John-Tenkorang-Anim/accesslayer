"use client";

/**
 * Hide or show the sidebar on document pages, so the text can have the whole
 * window.
 *
 * The choice is a reading preference (data-contents on <html>), saved like the
 * others and applied before paint. Two buttons share it: "Hide" inside the
 * sidebar, and "Contents" at the start of the top bar while it is hidden. CSS
 * shows whichever fits, so they never disagree.
 */

import { PanelLeftClose, PanelLeftOpen } from "lucide-react";

import { setPreference } from "@/lib/preferences";

function setContents(value: "show" | "hide") {
  setPreference("contents", value);
  const target = document.getElementById(value === "hide" ? "contents-show" : "contents-hide");
  target?.focus();
}

export function HideContentsButton() {
  return (
    <button
      type="button"
      id="contents-hide"
      className="contents-hide"
      aria-label="Hide contents"
      title="Hide contents (more room to read)"
      onClick={() => setContents("hide")}
    >
      <PanelLeftClose size={18} aria-hidden="true" />
    </button>
  );
}

export function ShowContentsButton() {
  return (
    <button
      type="button"
      id="contents-show"
      className="contents-show"
      aria-controls="contents"
      onClick={() => setContents("show")}
    >
      <PanelLeftOpen size={18} aria-hidden="true" />
      <span>Contents</span>
    </button>
  );
}
