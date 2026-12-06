"use client";

/**
 * "Reading settings": the "aA" button in the top bar opens every reading
 * preference in a modal dialog.
 *
 * Uses the native <dialog> element, which traps focus, closes on Escape and
 * is announced as a dialog by screen readers. Focus returns to the button.
 */

import { Type } from "lucide-react";
import { useRef, useState } from "react";

import { PreferencesForm } from "./PreferencesForm";

export function SettingsDialog() {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const openerRef = useRef<HTMLButtonElement>(null);
  // Mount the form only while open, so it always shows the saved values.
  const [open, setOpen] = useState(false);

  return (
    <>
      <button
        ref={openerRef}
        type="button"
        className="icon-button"
        aria-haspopup="dialog"
        aria-label="Reading settings"
        title="Reading settings"
        onClick={() => {
          setOpen(true);
          dialogRef.current?.showModal();
        }}
      >
        <Type size={18} aria-hidden="true" />
      </button>
      <dialog
        ref={dialogRef}
        className="settings"
        aria-labelledby="settings-title"
        onClose={() => {
          setOpen(false);
          openerRef.current?.focus();
        }}
      >
        <div className="settings-header">
          <h2 id="settings-title">Reading settings</h2>
          <button type="button" className="button-outline button-small" onClick={() => dialogRef.current?.close()}>
            Done
          </button>
        </div>
        <div className="settings-body">
          <p className="hint">Changes apply right away and are saved in this browser.</p>
          {open && <PreferencesForm idPrefix="dlg" />}
        </div>
      </dialog>
    </>
  );
}
