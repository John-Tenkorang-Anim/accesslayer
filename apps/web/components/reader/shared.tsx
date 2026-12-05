/**
 * Pieces shared by figure, table and equation blocks.
 */

import type { GeneratedText } from "@/lib/ir";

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
      <p className="ai-badge">Described by AI · may contain mistakes</p>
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
      <p className="ai-note">
        {generated.model}, prompt {generated.prompt_version}
      </p>
    </div>
  );
}
