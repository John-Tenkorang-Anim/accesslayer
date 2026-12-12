"use client";

/**
 * Settings, laid out like a file explorer: the groups are listed on the
 * left (Text, Layout, …, AI model), and choosing one shows its settings and
 * their options on the right.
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
  const [selected, setSelected] = useState<string>(initial === AI_KEY ? AI_KEY : PREFERENCE_GROUPS[0]);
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

  const detailId = `${baseId}-detail`;
  const sections = [...PREFERENCE_GROUPS, AI_KEY];

  return (
    <div className="settings-panel" data-view={view}>
      <nav className="settings-nav" aria-label="Settings">
        <ul role="list">
          {sections.map((key) => (
            <li key={key}>
              <NavItem
                label={key === AI_KEY ? "AI model" : key}
                current={selected === key}
                controls={detailId}
                onClick={() => choose(key)}
              />
            </li>
          ))}
        </ul>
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
        <Heading id={`${detailId}-title`} className="settings-detail-title">
          {selected === AI_KEY ? "AI model" : selected}
        </Heading>
        {selected === AI_KEY ? (
          <AIConnectionForm />
        ) : (
          <>
            {PREFERENCES.filter((p) => p.group === selected).map((pref) => (
              <fieldset key={pref.key} className="settings-options">
                <legend className="settings-option-title">{pref.label}</legend>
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
              </fieldset>
            ))}
            {selected === "Text" && (
              <p className="preview-text">
                The quick brown fox jumps over the lazy dog. Figures, tables and equations keep
                a link to the page they came from.
              </p>
            )}
          </>
        )}
      </section>
    </div>
  );
}

function NavItem({
  label,
  current,
  controls,
  onClick,
}: {
  label: string;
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
      <ChevronRight size={14} aria-hidden="true" className="settings-nav-chevron" />
    </button>
  );
}
