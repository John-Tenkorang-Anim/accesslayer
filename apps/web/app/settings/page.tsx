import type { Metadata } from "next";

import { AppShell } from "@/components/AppShell";
import { AIConnectionForm } from "@/features/settings/AIConnectionForm";

export const metadata: Metadata = { title: "Settings" };

export default function SettingsPage() {
  return (
    <AppShell current="settings">
      <main id="main" className="page-main narrow" tabIndex={-1}>
        <header className="page-header">
          <p className="eyebrow">Settings</p>
          <h1>AI model</h1>
          <p className="lead-small">
            Connect a model to explain passages, answer questions, write practice questions and
            describe figures. Everything else works without one.
          </p>
        </header>
        <AIConnectionForm />
      </main>
    </AppShell>
  );
}
