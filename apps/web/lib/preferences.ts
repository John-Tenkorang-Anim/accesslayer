/**
 * Reading preferences.
 *
 * These are capabilities people choose, not "modes" tied to a disability
 * (README section 40). Each preference becomes a data attribute on <html>
 * (e.g. data-text-size="150"), and globals.css does the rest, so preferences
 * apply before the page is painted and work without client-side rendering.
 */

export type Preference = {
  key: string;
  label: string;
  group: (typeof PREFERENCE_GROUPS)[number];
  hint?: string;
  options: { value: string; label: string }[];
  defaultValue: string;
};

export const PREFERENCES: Preference[] = [
  {
    key: "textSize",
    label: "Text size",
    group: "Text",
    options: [
      { value: "100", label: "Default" },
      { value: "125", label: "Large" },
      { value: "150", label: "Larger" },
      { value: "200", label: "Largest" },
    ],
    defaultValue: "100",
  },
  {
    key: "font",
    label: "Font",
    group: "Text",
    options: [
      { value: "sans", label: "Clean (system font)" },
      { value: "serif", label: "Book (serif)" },
      { value: "wide", label: "Wide letters (Verdana)" },
    ],
    defaultValue: "sans",
  },
  {
    key: "spacing",
    label: "Line spacing",
    group: "Text",
    options: [
      { value: "normal", label: "Normal" },
      { value: "relaxed", label: "Relaxed" },
      { value: "loose", label: "Extra" },
    ],
    defaultValue: "normal",
  },
  {
    key: "letterSpacing",
    label: "Letter spacing",
    group: "Text",
    options: [
      { value: "normal", label: "Standard" },
      { value: "wide", label: "Wider" },
      { value: "wider", label: "Widest" },
    ],
    defaultValue: "normal",
  },
  {
    key: "width",
    label: "Reading width",
    group: "Layout",
    hint: "Shorter lines are easier to track; wider pages show more at once.",
    options: [
      { value: "narrow", label: "Narrow" },
      { value: "medium", label: "Comfortable" },
      { value: "wide", label: "Wide" },
      { value: "full", label: "Full width" },
    ],
    defaultValue: "medium",
  },
  {
    key: "contents",
    label: "Contents sidebar",
    group: "Layout",
    hint: "Hide it to give the whole window to the text.",
    options: [
      { value: "show", label: "Show" },
      { value: "hide", label: "Hide" },
    ],
    defaultValue: "show",
  },
  {
    key: "panel",
    label: "Insights panel beside the text",
    group: "Layout",
    hint: "On wide screens. On smaller screens it opens over the page when you ask for it.",
    options: [
      { value: "show", label: "Show" },
      { value: "hide", label: "Hide" },
    ],
    defaultValue: "show",
  },
  {
    key: "complexity",
    label: "Visual complexity",
    group: "Layout",
    hint: "Reduced hides decorations and extra buttons; everything stays reachable from menus.",
    options: [
      { value: "standard", label: "Standard" },
      { value: "reduced", label: "Reduced" },
    ],
    defaultValue: "standard",
  },
  {
    key: "theme",
    label: "Colors",
    group: "Color and motion",
    options: [
      { value: "system", label: "Match my device" },
      { value: "light", label: "Light" },
      { value: "dark", label: "Dark" },
      { value: "contrast", label: "High contrast" },
      { value: "sepia", label: "Soft (sepia)" },
    ],
    defaultValue: "system",
  },
  {
    key: "motion",
    label: "Animation",
    group: "Color and motion",
    options: [
      { value: "system", label: "Match my device" },
      { value: "reduce", label: "Reduce" },
    ],
    defaultValue: "system",
  },
  {
    key: "descriptions",
    label: "Figure descriptions",
    group: "Figures, tables and math",
    options: [
      { value: "concise", label: "Concise" },
      { value: "detailed", label: "Detailed" },
    ],
    defaultValue: "concise",
  },
  {
    key: "mathSpeech",
    label: "Equations in words",
    group: "Figures, tables and math",
    hint: "Shows each equation read out in words under it (screen readers always get it).",
    options: [
      { value: "hide", label: "Only when asked" },
      { value: "show", label: "Under every equation" },
    ],
    defaultValue: "hide",
  },
  {
    key: "tables",
    label: "Show tables as",
    group: "Figures, tables and math",
    options: [
      { value: "grid", label: "A grid" },
      { value: "list", label: "A list, one row at a time" },
    ],
    defaultValue: "grid",
  },
  {
    key: "speechRate",
    label: "Read-aloud speed",
    group: "Listening",
    options: [
      { value: "0.8", label: "Slower" },
      { value: "1", label: "Normal speed" },
      { value: "1.25", label: "Faster" },
      { value: "1.5", label: "Fastest" },
    ],
    defaultValue: "1",
  },
  {
    key: "citations",
    label: "Citation marks in the text",
    group: "Source",
    hint: "Marks like [12] open their reference when chosen. Hide them to read without interruptions.",
    options: [
      { value: "show", label: "Show" },
      { value: "hide", label: "Hide" },
    ],
    defaultValue: "show",
  },
  {
    key: "pageMarkers",
    label: "Original page numbers",
    group: "Source",
    hint: "Useful when citing a page.",
    options: [
      { value: "show", label: "Show" },
      { value: "hide", label: "Hide" },
    ],
    defaultValue: "show",
  },
];

/** Preference groups, in the order they are shown. */
export const PREFERENCE_GROUPS = [
  "Text",
  "Layout",
  "Color and motion",
  "Figures, tables and math",
  "Listening",
  "Source",
] as const;

export const STORAGE_KEY = "accesslayer-preferences";

export type Preferences = Record<string, string>;

export function defaults(): Preferences {
  return Object.fromEntries(PREFERENCES.map((p) => [p.key, p.defaultValue]));
}

export function load(): Preferences {
  try {
    const stored = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "{}");
    return { ...defaults(), ...stored };
  } catch {
    return defaults();
  }
}

export function apply(prefs: Preferences): void {
  for (const [key, value] of Object.entries(prefs)) {
    document.documentElement.dataset[key] = value;
  }
}

export function save(prefs: Preferences): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(prefs));
  } catch {
    /* private browsing: preferences last for this page only */
  }
}

/** Change one preference: saved, applied at once, and announced to listeners. */
export function setPreference(key: string, value: string): void {
  const prefs = { ...load(), [key]: value };
  save(prefs);
  apply(prefs);
}

/**
 * Inline script for <head>: applies saved preferences before first paint, so
 * the page never flashes at the wrong size or color.
 */
export const APPLY_BEFORE_PAINT = `(function(){try{var d=${JSON.stringify(
  defaults(),
)};var s=JSON.parse(localStorage.getItem(${JSON.stringify(
  STORAGE_KEY,
)})||"{}");for(var k in d){document.documentElement.dataset[k]=s[k]||d[k];}}catch(e){}})();`;
