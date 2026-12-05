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
  hint?: string;
  options: { value: string; label: string }[];
  defaultValue: string;
};

export const PREFERENCES: Preference[] = [
  {
    key: "textSize",
    label: "Text size",
    options: [
      { value: "100", label: "Default" },
      { value: "125", label: "Large" },
      { value: "150", label: "Larger" },
      { value: "200", label: "Largest" },
    ],
    defaultValue: "100",
  },
  {
    key: "spacing",
    label: "Line spacing",
    options: [
      { value: "normal", label: "Normal" },
      { value: "relaxed", label: "Relaxed" },
      { value: "loose", label: "Extra" },
    ],
    defaultValue: "normal",
  },
  {
    key: "font",
    label: "Font",
    options: [
      { value: "serif", label: "Book (serif)" },
      { value: "sans", label: "Clean (sans-serif)" },
      { value: "wide", label: "Wide letters (Verdana)" },
    ],
    defaultValue: "serif",
  },
  {
    key: "theme",
    label: "Colors",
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
    key: "width",
    label: "Page width",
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
    hint: "Hide it to give the whole window to the text.",
    options: [
      { value: "show", label: "Show" },
      { value: "hide", label: "Hide" },
    ],
    defaultValue: "show",
  },
  {
    key: "tables",
    label: "Show tables as",
    options: [
      { value: "grid", label: "A grid" },
      { value: "list", label: "A list, one row at a time" },
    ],
    defaultValue: "grid",
  },
  {
    key: "pageMarkers",
    label: "Original page numbers",
    hint: "Useful when citing a page.",
    options: [
      { value: "show", label: "Show" },
      { value: "hide", label: "Hide" },
    ],
    defaultValue: "show",
  },
  {
    key: "sourceLinks",
    label: "Links to the original next to each paragraph",
    options: [
      { value: "hide", label: "Hide" },
      { value: "show", label: "Show" },
    ],
    defaultValue: "hide",
  },
  {
    key: "motion",
    label: "Animation",
    options: [
      { value: "system", label: "Match my device" },
      { value: "reduce", label: "Reduce" },
    ],
    defaultValue: "system",
  },
];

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

/**
 * Inline script for <head>: applies saved preferences before first paint, so
 * the page never flashes at the wrong size or color.
 */
export const APPLY_BEFORE_PAINT = `(function(){try{var d=${JSON.stringify(
  defaults(),
)};var s=JSON.parse(localStorage.getItem(${JSON.stringify(
  STORAGE_KEY,
)})||"{}");for(var k in d){document.documentElement.dataset[k]=s[k]||d[k];}}catch(e){}})();`;
