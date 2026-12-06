"use client";

/**
 * One quiet "•••" button under a figure, table or equation.
 *
 * The things you can do with a block (explain it, ask about it, see the words
 * in it, open the original page, report a problem) stay out of sight until
 * asked for, so the page shows the content and nothing else.
 */

import { useId, useState } from "react";

import { MoreIcon } from "./Passage";

export function BlockMore({ label, children }: { label: string; children: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <div className="block-more">
      <button
        type="button"
        className="icon-button block-more-button"
        aria-expanded={open}
        aria-controls={id}
        aria-label={`More for ${label}`}
        title="More"
        onClick={() => setOpen((v) => !v)}
      >
        <MoreIcon />
      </button>
      <div id={id} className="block-actions" hidden={!open}>
        {children}
      </div>
    </div>
  );
}
