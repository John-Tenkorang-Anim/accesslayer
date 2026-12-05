/**
 * Pieces shared by figure, table and equation blocks.
 */

import { pageImageUrl, sourcePageHref } from "@/lib/api";
import type { GeneratedText, SourceRef } from "@/lib/ir";

/**
 * "View original": a disclosure holding an image of the original region.
 * The image only loads when opened (lazy), and a link opens the full page.
 */
export function ViewOriginal({
  documentId,
  source,
  what,
  wholePage = false,
}: {
  documentId: string;
  source?: SourceRef;
  what: string;
  wholePage?: boolean;
}) {
  if (!source) return null;
  return (
    <details>
      <summary>View original {what}</summary>
      <img
        loading="lazy"
        src={pageImageUrl(documentId, source.page, wholePage ? undefined : source)}
        alt={`Image of the original ${what} from page ${source.page} of the PDF`}
      />
      <p>
        <a href={sourcePageHref(documentId, source)}>Open page {source.page} of the original</a>
      </p>
    </details>
  );
}

/** A clearly labeled box for anything an AI model wrote. */
export function AiContent({
  generated,
  children,
}: {
  generated: GeneratedText;
  children: React.ReactNode;
}) {
  return (
    <div className="ai-content">
      <p className="ai-badge">
        Written by AI <span className="visually-hidden">, may contain mistakes</span>
        <span aria-hidden="true">· may contain mistakes</span>
      </p>
      {children}
      {generated.uncertain.length > 0 && (
        <>
          <p className="field-label">The AI was not sure about:</p>
          <ul>
            {generated.uncertain.map((item, i) => (
              <li key={i}>{item}</li>
            ))}
          </ul>
        </>
      )}
      <p className="hint">
        {generated.model}, prompt {generated.prompt_version}
      </p>
    </div>
  );
}
