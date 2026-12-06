import type { Metadata, Viewport } from "next";
import Script from "next/script";

import { APPLY_BEFORE_PAINT, defaults } from "@/lib/preferences";

import "@fontsource-variable/inter";
import "@/styles/tokens.css";
import "@/styles/base.css";
import "@/styles/shell.css";
import "@/styles/landing.css";
import "@/styles/workspace.css";
import "@/styles/reader.css";
import "@/styles/code.css";
import "@/styles/study.css";
import "@/styles/explorer.css";
import "@/styles/system.css";

export const metadata: Metadata = {
  title: { default: "accessLayer: accessible versions of your documents", template: "%s · accessLayer" },
  description:
    "Turn complex documents into accessible, navigable, interactive reading: headings, readable equations, real tables and understandable figures.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  // Never block pinch-zoom: people with low vision depend on it.
};

/** Default preferences as data attributes, so CSS works before any script runs. */
const defaultAttributes = Object.fromEntries(
  Object.entries(defaults()).map(([key, value]) => [
    `data-${key.replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`)}`,
    value,
  ]),
);

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    // The inline script may change data-* attributes before React hydrates.
    <html lang="en" data-scroll-behavior="smooth" {...defaultAttributes} suppressHydrationWarning>
      <body>
        <Script id="apply-preferences" strategy="beforeInteractive">
          {APPLY_BEFORE_PAINT}
        </Script>
        <div className="skip-links">
          <a href="#main">Skip to main content</a>
        </div>
        {children}
      </body>
    </html>
  );
}
