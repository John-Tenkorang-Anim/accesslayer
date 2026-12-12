/**
 * The application frame: a persistent sidebar (brand, upload, main
 * navigation, and on document pages the document's outline) and a top bar.
 *
 *   ┌──────────┬──────────────────────────────────────┐
 *   │ brand    │ top bar: back · page tools · theme · ⚙ │
 *   │ upload   ├──────────────────────────────────────┤
 *   │ nav      │                                      │
 *   │ outline  │            page content              │
 *   └──────────┴──────────────────────────────────────┘
 *
 * Landmarks: the sidebar is an <aside> holding two <nav>s (Main, and the
 * document's Contents); the page content is <main id="main">, the target of
 * the skip link. On narrow screens the sidebar sits above the page.
 */

import { House, Library, ScanSearch, Upload } from "lucide-react";
import Link from "next/link";

import { AccountMenu } from "@/features/account/AccountMenu";
import { SettingsDialog } from "@/features/preferences/SettingsDialog";

import { BackButton } from "./BackButton";
import { Brand } from "./Brand";
import { ThemeToggle } from "./ThemeToggle";

export type Section = "workspace" | "documents" | "explorer";

const NAV: { key: Section; href: string; label: string; Icon: typeof House }[] = [
  { key: "workspace", href: "/workspace", label: "Overview", Icon: House },
  { key: "documents", href: "/workspace#documents", label: "My documents", Icon: Library },
  { key: "explorer", href: "/explorer", label: "Visual explorer", Icon: ScanSearch },
];

export function AppShell({
  current,
  layout = "page",
  back = "/workspace",
  sidebar,
  topbarStart,
  topbarEnd,
  children,
}: {
  current?: Section;
  layout?: "page" | "reader" | "focus";
  /** Where the back arrow goes when there is no previous page; null hides it. */
  back?: string | null;
  /** Extra sidebar content under the main navigation (e.g. a document outline). */
  sidebar?: React.ReactNode;
  topbarStart?: React.ReactNode;
  topbarEnd?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <div className="app" data-layout={layout}>
      <aside className="sidebar" aria-label="AccessLayer">
        <div className="sidebar-top">
          <Brand href="/" />
        </div>
        <Link href="/workspace#upload" className="button sidebar-upload">
          <Upload size={18} aria-hidden="true" />
          Upload document
        </Link>
        <nav aria-label="Main" className="sidebar-nav">
          <ul role="list">
            {NAV.map(({ key, href, label, Icon }) => (
              <li key={key}>
                <Link href={href} aria-current={current === key ? "page" : undefined}>
                  <Icon size={18} aria-hidden="true" />
                  {label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
        {sidebar}
        <AccountMenu />
      </aside>

      <div className="app-main">
        <header className="topbar">
          <div className="topbar-start">
            {back !== null && current !== "workspace" && <BackButton fallback={back} />}
            {topbarStart}
          </div>
          <div className="topbar-end">
            {topbarEnd}
            <ThemeToggle />
            <SettingsDialog />
          </div>
        </header>
        {children}
      </div>
    </div>
  );
}
