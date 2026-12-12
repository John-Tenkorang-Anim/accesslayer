"use client";

/**
 * The gear button at the top right of every page. It opens Settings
 * (reading preferences and the AI model) in a modal dialog.
 *
 * Uses the native <dialog> element, which traps focus, closes on Escape and
 * is announced as a dialog by screen readers. Focus returns to the button.
 */

import { Settings, X } from "lucide-react";
import { useRef, useState } from "react";

import { SettingsPanel } from "@/features/settings/SettingsPanel";

export function SettingsDialog() {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const openerRef = useRef<HTMLButtonElement>(null);
  // Mount the panel only while open, so it always shows the saved values.
  const [open, setOpen] = useState(false);

  return (
    <>
      <button
        ref={openerRef}
        type="button"
        className="icon-button"
        aria-haspopup="dialog"
        aria-label="Settings"
        title="Settings"
        onClick={() => {
          setOpen(true);
          dialogRef.current?.showModal();
        }}
      >
        <Settings size={18} aria-hidden="true" />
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
          <h2 id="settings-title">Settings</h2>
          <button
            type="button"
            className="icon-button"
            aria-label="Close settings"
            onClick={() => dialogRef.current?.close()}
          >
            <X size={18} aria-hidden="true" />
          </button>
        </div>
        {open && <SettingsPanel />}
      </dialog>
    </>
  );
}
