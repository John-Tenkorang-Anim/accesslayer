import type { Metadata } from "next";

import { AppShell } from "@/components/AppShell";
import { PreferencesForm } from "@/features/preferences/PreferencesForm";

export const metadata: Metadata = { title: "Reading preferences" };

export default function PreferencesPage() {
  return (
    <AppShell current="preferences">
      <main id="main" className="page-main narrow" tabIndex={-1}>
        <header className="page-header">
          <p className="eyebrow">Preferences</p>
          <h1>Reading preferences</h1>
          <p className="lead-small">
            Choose how documents look and sound. Changes apply at once, to every document, and
            are saved in this browser. The same settings are in the “aA” button on every page.
          </p>
        </header>
        <div className="card">
          <PreferencesForm idPrefix="page" headingLevel={2} />
        </div>
      </main>
    </AppShell>
  );
}
