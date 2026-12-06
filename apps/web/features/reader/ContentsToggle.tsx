"use client";

/**
 * Hide or show the Contents sidebar, so the text can have the whole window.
 *
 * The choice is a reading preference (data-contents on <html>), saved like the
 * others and applied before paint. Two buttons share it: "Hide" inside the
 * sidebar, and "Contents" pinned to the left edge while it is hidden. CSS
 * shows whichever fits, so they never disagree.
 */

import { apply, load, save } from "@/lib/preferences";

function setContents(value: "show" | "hide") {
  const prefs = { ...load(), contents: value };
  save(prefs);
  apply(prefs);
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
      <SidebarIcon />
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
      <SidebarIcon />
      <span>Contents</span>
    </button>
  );
}

function SidebarIcon() {
  return (
    <svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true" focusable="false">
      <rect x="2.5" y="3.5" width="15" height="13" rx="2.5" fill="none" stroke="currentColor" strokeWidth="1.5" />
      <line x1="8" y1="3.5" x2="8" y2="16.5" stroke="currentColor" strokeWidth="1.5" />
    </svg>
  );
}
