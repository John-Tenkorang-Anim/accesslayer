"use client";

/**
 * A figure image you can enlarge.
 *
 * The image is the figure itself (SVG for drawings, the original picture
 * otherwise), shown on a white "paper" surface so it reads well in any theme.
 * Pressing it opens a full-screen viewer with zoom controls; Escape closes it.
 */

import { useRef, useState } from "react";

const ZOOMS = [1, 1.5, 2, 3, 4];

export function FigureImage({ src, alt, label }: { src: string; alt: string; label: string }) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const openerRef = useRef<HTMLButtonElement>(null);
  const [zoom, setZoom] = useState(0);
  const [failed, setFailed] = useState(false);

  if (failed) {
    return <p className="hint">The image of this figure could not be loaded.</p>;
  }

  const step = (delta: number) =>
    setZoom((z) => Math.min(ZOOMS.length - 1, Math.max(0, z + delta)));

  return (
    <>
      <button
        ref={openerRef}
        type="button"
        className="figure-frame"
        onClick={() => {
          setZoom(0);
          dialogRef.current?.showModal();
        }}
        aria-label={`Enlarge ${label}`}
      >
        <img src={src} alt={alt} loading="lazy" onError={() => setFailed(true)} />
      </button>
      <dialog
        ref={dialogRef}
        className="lightbox"
        aria-label={label}
        onClose={() => openerRef.current?.focus()}
        onKeyDown={(e) => {
          if (e.key === "+" || e.key === "=") step(1);
          if (e.key === "-") step(-1);
        }}
      >
        <div className="lightbox-bar">
          <span className="lightbox-title">{label}</span>
          <div className="lightbox-controls">
            <button type="button" className="icon-button" aria-label="Zoom out" onClick={() => step(-1)} disabled={zoom === 0}>
              −
            </button>
            <span aria-live="polite" className="zoom-level">
              {Math.round(ZOOMS[zoom] * 100)}%
            </span>
            <button type="button" className="icon-button" aria-label="Zoom in" onClick={() => step(1)} disabled={zoom === ZOOMS.length - 1}>
              +
            </button>
            <button type="button" className="button button-plain" onClick={() => dialogRef.current?.close()}>
              Done
            </button>
          </div>
        </div>
        <div className="lightbox-stage" tabIndex={0} aria-label="Figure, scroll to pan">
          <img src={src} alt={alt} style={{ width: `${ZOOMS[zoom] * 100}%` }} />
        </div>
      </dialog>
    </>
  );
}
