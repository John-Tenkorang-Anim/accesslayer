import type { Metadata } from "next";

import { AppShell } from "@/components/AppShell";
import { SettingsPanel } from "@/features/settings/SettingsPanel";

export const metadata: Metadata = { title: "Settings" };

type Props = { searchParams: Promise<Record<string, string | undefined>> };

export default async function SettingsPage({ searchParams }: Props) {
  const { show } = await searchParams;
  return (
    <AppShell>
      <main id="main" className="page-main" tabIndex={-1}>
        <header className="page-header">
          <h1>Settings</h1>
        </header>
        <div className="card settings-card">
          <SettingsPanel initial={show} headingLevel={2} />
        </div>
      </main>
    </AppShell>
  );
}
