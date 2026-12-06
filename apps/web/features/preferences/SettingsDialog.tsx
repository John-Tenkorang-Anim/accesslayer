"use client";

/**
 * "Reading settings": a modal dialog with every reading preference.
 *
 * Uses the native <dialog> element, which traps focus, closes on Escape and
 * is announced as a dialog by screen readers. Changes apply immediately so
 * people can see (and hear) the effect, and are saved in this browser only.
 */

import { useEffect, useRef, useState } from "react";

import { PREFERENCES, type Preferences, apply, defaults, load, save } from "@/lib/preferences";

export function SettingsDialog() {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const openerRef = useRef<HTMLButtonElement>(null);
  const [prefs, setPrefs] = useState<Preferences>(defaults);
  const [status, setStatus] = useState("");

  useEffect(() => setPrefs(load()), []);

  function open() {
    setPrefs(load());
    setStatus("");
    dialogRef.current?.showModal();
  }

  function close() {
    dialogRef.current?.close();
  }

  function update(key: string, value: string) {
    const next = { ...prefs, [key]: value };
    setPrefs(next);
    apply(next);
    save(next);
  }

  function reset() {
    const next = defaults();
    setPrefs(next);
    apply(next);
    save(next);
    setStatus("All settings are back to their defaults.");
  }

  return (
    <>
      <button
        ref={openerRef}
        type="button"
        className="button-secondary"
        onClick={open}
        aria-haspopup="dialog"
      >
        Reading settings
      </button>
      <dialog
        ref={dialogRef}
        className="settings"
        aria-labelledby="settings-title"
        onClose={() => openerRef.current?.focus()}
      >
        <div className="settings-header">
          <h2 id="settings-title">Reading settings</h2>
          <button type="button" className="button-secondary" onClick={close}>
            Close
          </button>
        </div>
        <div className="settings-body">
          <p className="hint">
            Changes apply right away and are saved in this browser only.
          </p>
          <p className="preview-text">
            Preview: Reading order can be recovered from the layout of the page.
          </p>
          {PREFERENCES.map((pref) => (
            <fieldset key={pref.key}>
              <legend>{pref.label}</legend>
              {pref.hint && <p className="hint">{pref.hint}</p>}
              {pref.options.map((option) => {
                const id = `pref-${pref.key}-${option.value}`;
                return (
                  <div className="choice" key={option.value}>
                    <input
                      type="radio"
                      id={id}
                      name={pref.key}
                      value={option.value}
                      checked={prefs[pref.key] === option.value}
                      onChange={() => update(pref.key, option.value)}
                    />
                    <label htmlFor={id}>{option.label}</label>
                  </div>
                );
              })}
            </fieldset>
          ))}
        </div>
        <div className="settings-footer">
          <button type="button" onClick={close}>
            Done
          </button>
          <button type="button" className="button-secondary" onClick={reset}>
            Reset to defaults
          </button>
          <p role="status" className="hint">
            {status}
          </p>
        </div>
      </dialog>
    </>
  );
}
