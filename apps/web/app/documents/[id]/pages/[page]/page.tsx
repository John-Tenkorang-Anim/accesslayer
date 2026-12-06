import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ApiError, pageImageUrl } from "@/lib/api";
import { server } from "@/lib/serverApi";

export const metadata: Metadata = { title: "Original page" };

type Props = {
  params: Promise<{ id: string; page: string }>;
  searchParams: Promise<Record<string, string | undefined>>;
};

/**
 * Shows a page of the original PDF, and the region a piece of content came
 * from when one is given. This is the provenance view: from anything in the
 * accessible version you can get back to exactly where it came from.
 */
export default async function OriginalPage({ params, searchParams }: Props) {
  const { id, page } = await params;
  const query = await searchParams;
  const pageNumber = Number(page);
  if (!Number.isInteger(pageNumber) || pageNumber < 1) notFound();
  // Only the document's owner may see its pages.
  try {
    await server.document(id);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) notFound();
    throw err;
  }

  const coords = ["x0", "y0", "x1", "y1"].map((k) => Number(query[k]));
  const region = coords.every(Number.isFinite)
    ? {
        page: pageNumber,
        bbox: { x0: coords[0], y0: coords[1], x1: coords[2], y1: coords[3] },
      }
    : undefined;

  return (
    <AppShell current="documents">
    <main id="main" className="page-main narrow page-view" tabIndex={-1}>
      <p>
        <Link href={`/documents/${id}`}>Back to the accessible version</Link>
      </p>
      <h1>Page {pageNumber} of the original</h1>
      <p className="hint">
        This is an image of the original PDF page. The accessible version has the same content as
        text.
      </p>
      {region && (
        <>
          <h2>The part you came from</h2>
          <img
            src={pageImageUrl(id, pageNumber, region)}
            alt={`Image of the selected region of page ${pageNumber}`}
          />
          <h2>The whole page</h2>
        </>
      )}
      <img src={pageImageUrl(id, pageNumber)} alt={`Image of page ${pageNumber} of the PDF`} />
    </main>
    </AppShell>
  );
}
