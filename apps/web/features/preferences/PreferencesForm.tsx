"use client";

/**
 * Every reading preference, grouped. Used by the Reading settings dialog and
 * the Reading preferences page. Changes apply at once (so people can see and
 * hear the effect) and are saved in this browser.
 *
 * These are capabilities people choose, never categories of disability.
 */

import { useEffect, useState } from "react";

import {
  PREFERENCES,
  PREFERENCE_GROUPS,
  type Preferences,
  apply,
  defaults,
  load,
  save,
} from "@/lib/preferences";

export function PreferencesForm({ idPrefix = "pref", headingLevel = 3 }: { idPrefix?: string; headingLevel?: 2 | 3 }) {
  const [prefs, setPrefs] = useState<Preferences>(defaults);
  const [status, setStatus] = useState("");
  const Heading = `h${headingLevel}` as "h3";

  useEffect(() => setPrefs(load()), []);

  function update(key: string, value: string) {
    const next = { ...load(), ...prefs, [key]: value };
    setPrefs(next);
    apply(next);
    save(next);
    setStatus("");
  }

  function reset() {
    const next = defaults();
    setPrefs(next);
    apply(next);
    save(next);
    setStatus("All preferences are back to their defaults.");
  }

  return (
    <div className="preferences">
      <p className="preview-text">
        Preview: reading order can be recovered from the layout of the page, and every figure
        keeps a link to where it came from.
      </p>
      {PREFERENCE_GROUPS.map((group) => (
        <section key={group} className="pref-group" aria-labelledby={`${idPrefix}-${slug(group)}`}>
          <Heading id={`${idPrefix}-${slug(group)}`} className="pref-group-title">
            {group}
          </Heading>
          {PREFERENCES.filter((p) => p.group === group).map((pref) => (
            <fieldset key={pref.key} className="pref">
              <legend>{pref.label}</legend>
              {pref.hint && <p className="hint">{pref.hint}</p>}
              <div className="pref-options">
                {pref.options.map((option) => {
                  const id = `${idPrefix}-${pref.key}-${option.value}`;
                  return (
                    <div className="choice" key={option.value}>
                      <input
                        type="radio"
                        id={id}
                        name={`${idPrefix}-${pref.key}`}
                        value={option.value}
                        checked={prefs[pref.key] === option.value}
                        onChange={() => update(pref.key, option.value)}
                      />
                      <label htmlFor={id}>{option.label}</label>
                    </div>
                  );
                })}
              </div>
            </fieldset>
          ))}
        </section>
      ))}
      <div className="row">
        <button type="button" className="button-outline" onClick={reset}>
          Reset to defaults
        </button>
        <p role="status" className="hint">
          {status}
        </p>
      </div>
    </div>
  );
}

function slug(text: string): string {
  return text.toLowerCase().replace(/[^a-z]+/g, "-");
}
