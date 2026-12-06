"use client";

/**
 * Light / dark switch for the top bar. It changes the "Colors" reading
 * preference, so it is saved and applied before paint like every other one.
 * High contrast and sepia stay in Reading settings.
 */

import { Moon, Sun } from "lucide-react";
import { useEffect, useState } from "react";

import { load, setPreference } from "@/lib/preferences";

function isDark(theme: string): boolean {
  if (theme === "dark" || theme === "contrast") return true;
  if (theme === "system") return window.matchMedia("(prefers-color-scheme: dark)").matches;
  return false;
}

export function ThemeToggle() {
  const [dark, setDark] = useState<boolean | null>(null);
  useEffect(() => setDark(isDark(load().theme)), []);

  return (
    <button
      type="button"
      className="icon-button"
      aria-label={dark ? "Use light colors" : "Use dark colors"}
      title={dark ? "Light colors" : "Dark colors"}
      onClick={() => {
        const next = dark ? "light" : "dark";
        setPreference("theme", next);
        setDark(!dark);
      }}
    >
      {dark ? <Sun size={18} aria-hidden="true" /> : <Moon size={18} aria-hidden="true" />}
    </button>
  );
}
