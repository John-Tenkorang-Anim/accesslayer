import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { ProcessingStatus } from "@/features/upload/ProcessingStatus";
import { Reader } from "@/features/reader/Reader";
import { ApiError, server } from "@/lib/api";

export const dynamic = "force-dynamic";

type Props = { params: Promise<{ id: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { id } = await params;
  try {
    const detail = await server.document(id);
    return { title: detail.title || detail.filename };
  } catch {
    return { title: "Document" };
  }
}

export default async function DocumentPage({ params }: Props) {
  const { id } = await params;
  let detail;
  try {
    detail = await server.document(id);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) notFound();
    throw err;
  }

  if (detail.status !== "READY") {
    return <ProcessingStatus initial={detail} />;
  }
  const [ir, config, annotations] = await Promise.all([
    server.semantic(id),
    server.config().catch(() => null),
    server.annotations(id).catch(() => []),
  ]);
  return <Reader detail={detail} ir={ir} config={config} annotations={annotations} />;
}
