import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { blockLabel } from "@/features/reader/labels";
import { FigureExplorer } from "@/features/visual-explorer/FigureExplorer";
import { ApiError } from "@/lib/api";
import type { FigureNode } from "@/lib/ir";
import { findMentions } from "@/lib/mentions";
import { server } from "@/lib/serverApi";

export const dynamic = "force-dynamic";

type Props = { params: Promise<{ id: string; figureId: string }> };

async function load(id: string, figureId: string) {
  try {
    const ir = await server.semantic(id);
    const figure = ir.nodes.find((n): n is FigureNode => n.id === figureId && n.type === "figure");
    return figure ? { ir, figure } : null;
  } catch (err) {
    if (err instanceof ApiError && (err.status === 404 || err.status === 409)) return null;
    throw err;
  }
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { id, figureId } = await params;
  const found = await load(id, figureId).catch(() => null);
  return { title: found ? `${blockLabel(found.figure)} · Visual explorer` : "Visual explorer" };
}

export default async function FigurePage({ params }: Props) {
  const { id, figureId } = await params;
  const found = await load(id, figureId);
  if (!found) notFound();
  const { ir, figure } = found;
  const mediaType = await server.figureType(id, figureId);

  return (
    <AppShell current="explorer" layout="focus" back={`/documents/${id}#${figureId}`}>
      <main id="main" className="page-main wide" tabIndex={-1}>
        <FigureExplorer
          documentId={id}
          documentTitle={ir.title}
          figure={figure}
          mentions={findMentions(ir)[figure.id] ?? []}
          mediaType={mediaType}
        />
      </main>
    </AppShell>
  );
}
