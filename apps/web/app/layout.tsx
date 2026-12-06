import type { Metadata, Viewport } from "next";
import Link from "next/link";
import Script from "next/script";

import { SettingsDialog } from "@/features/preferences/SettingsDialog";
import { APPLY_BEFORE_PAINT, defaults } from "@/lib/preferences";

import "./globals.css";

export const metadata: Metadata = {
  title: { default: "AccessLayer", template: "%s · AccessLayer" },
  description: "Turn academic PDFs into documents you can navigate and read your way.",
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
        <header className="site-header">
          <div className="site-header-inner">
            <Link href="/" className="brand">
              AccessLayer
            </Link>
            <nav aria-label="Site" className="site-nav">
              <Link href="/#documents">Your documents</Link>
              <SettingsDialog />
            </nav>
          </div>
        </header>
        {children}
        <footer className="site-footer">
          <p>
            AccessLayer is an experimental research tool. AI-written descriptions are always
            labeled and can contain mistakes; the original document is one click away.
          </p>
        </footer>
      </body>
    </html>
  );
}
