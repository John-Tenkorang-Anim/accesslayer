"use client";

/**
 * Settings, laid out like a file explorer: every setting is listed on the
 * left under its group, and choosing one shows its options on the right.
 * On narrow screens the list and the options take turns, with a back arrow.
 *
 * Used by the gear button's dialog and by the /settings page. Reading
 * preferences apply at once and are saved in this browser.
 */

import { ArrowLeft, ChevronRight } from "lucide-react";
import { useEffect, useId, useState } from "react";

import {
  PREFERENCES,
  PREFERENCE_GROUPS,
  type Preferences,
  apply,
  defaults,
  load,
  save,
} from "@/lib/preferences";

import { AIConnectionForm } from "./AIConnectionForm";

const AI_KEY = "ai";

export function SettingsPanel({ initial, headingLevel = 3 }: { initial?: string; headingLevel?: 2 | 3 }) {
  const Heading = `h${headingLevel}` as "h3";
  const [prefs, setPrefs] = useState<Preferences>(defaults);
  const [selected, setSelected] = useState(initial ?? PREFERENCES[0].key);
  const [view, setView] = useState<"list" | "detail">(initial ? "detail" : "list");
  const [status, setStatus] = useState("");
  const baseId = useId();

  useEffect(() => setPrefs(load()), []);

  function update(key: string, value: string) {
    const next = { ...load(), ...prefs, [key]: value };
    setPrefs(next);
    apply(next);
    save(next);
    setStatus("");
  }

  function resetAll() {
    const next = defaults();
    setPrefs(next);
    apply(next);
    save(next);
    setStatus("Reading settings reset.");
  }

  function choose(key: string) {
    setSelected(key);
    setView("detail");
  }

  const pref = PREFERENCES.find((p) => p.key === selected);
  const detailId = `${baseId}-detail`;

  return (
    <div className="settings-panel" data-view={view}>
      <nav className="settings-nav" aria-label="Settings">
        {PREFERENCE_GROUPS.map((group) => (
          <div key={group} className="settings-nav-group">
            <p className="settings-nav-title" id={`${baseId}-${slug(group)}`}>
              {group}
            </p>
            <ul role="list" aria-labelledby={`${baseId}-${slug(group)}`}>
              {PREFERENCES.filter((p) => p.group === group).map((p) => (
                <li key={p.key}>
                  <NavItem
                    label={p.label}
                    value={p.options.find((o) => o.value === prefs[p.key])?.label}
                    current={selected === p.key}
                    controls={detailId}
                    onClick={() => choose(p.key)}
                  />
                </li>
              ))}
            </ul>
          </div>
        ))}
        <div className="settings-nav-group">
          <p className="settings-nav-title" id={`${baseId}-ai`}>
            AI
          </p>
          <ul role="list" aria-labelledby={`${baseId}-ai`}>
            <li>
              <NavItem
                label="AI model"
                current={selected === AI_KEY}
                controls={detailId}
                onClick={() => choose(AI_KEY)}
              />
            </li>
          </ul>
        </div>
        <div className="settings-nav-foot">
          <button type="button" className="link-button" onClick={resetAll}>
            Reset reading settings
          </button>
          <p role="status" className="hint">
            {status}
          </p>
        </div>
      </nav>

      <section id={detailId} className="settings-detail" aria-labelledby={`${detailId}-title`}>
        <button type="button" className="settings-back" onClick={() => setView("list")}>
          <ArrowLeft size={16} aria-hidden="true" />
          All settings
        </button>
        {selected === AI_KEY ? (
          <>
            <Heading id={`${detailId}-title`} className="settings-detail-title">
              AI model
            </Heading>
            <AIConnectionForm />
          </>
        ) : (
          pref && (
            <fieldset className="settings-options">
              <legend id={`${detailId}-title`} className="settings-detail-title">
                {pref.label}
              </legend>
              {pref.hint && <p className="hint">{pref.hint}</p>}
              <div className="pref-options">
                {pref.options.map((option) => {
                  const id = `${baseId}-${pref.key}-${option.value}`;
                  return (
                    <div className="choice" key={option.value}>
                      <input
                        type="radio"
                        id={id}
                        name={`${baseId}-${pref.key}`}
                        value={option.value}
                        checked={prefs[pref.key] === option.value}
                        onChange={() => update(pref.key, option.value)}
                      />
                      <label htmlFor={id}>{option.label}</label>
                    </div>
                  );
                })}
              </div>
              {pref.group === "Text" && (
                <p className="preview-text">
                  The quick brown fox jumps over the lazy dog. Figures, tables and equations
                  keep a link to the page they came from.
                </p>
              )}
            </fieldset>
          )
        )}
      </section>
    </div>
  );
}

function NavItem({
  label,
  value,
  current,
  controls,
  onClick,
}: {
  label: string;
  value?: string;
  current: boolean;
  controls: string;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      className="settings-nav-item"
      aria-current={current ? "true" : undefined}
      aria-controls={controls}
      onClick={onClick}
    >
      <span className="settings-nav-label">{label}</span>
      {value && <span className="settings-nav-value">{value}</span>}
      <ChevronRight size={14} aria-hidden="true" className="settings-nav-chevron" />
    </button>
  );
}

function slug(text: string): string {
  return text.toLowerCase().replace(/[^a-z]+/g, "-");
}
