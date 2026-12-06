"use client";

/**
 * A figure's picture, its caption slot, and its action row, with a
 * full-screen viewer.
 *
 * The image is the figure itself (SVG for drawings, the original picture
 * otherwise), on a white "paper" surface so it reads well in any theme, and
 * scaled to the reading column, so a small chart is not lost in empty space.
 * Pressing it, or "Open full size", opens the viewer: zoom with + and -,
 * close with Escape (focus returns to where it was).
 */

import { Maximize2, ZoomIn, ZoomOut } from "lucide-react";
import { useRef, useState } from "react";

const ZOOMS = [1, 1.5, 2, 3, 4];

export function FigureImage({
  src,
  alt,
  label,
  caption,
  actions,
  more,
}: {
  src: string | null;
  alt: string;
  label: string;
  caption: React.ReactNode;
  actions?: React.ReactNode;
  more?: React.ReactNode;
}) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const returnRef = useRef<HTMLElement | null>(null);
  const [zoom, setZoom] = useState(0);
  const [failed, setFailed] = useState(false);
  const showImage = src !== null && !failed;

  const open = (from: HTMLElement) => {
    returnRef.current = from;
    setZoom(0);
    dialogRef.current?.showModal();
  };
  const step = (delta: number) => setZoom((z) => Math.min(ZOOMS.length - 1, Math.max(0, z + delta)));

  return (
    <>
      {showImage ? (
        <button
          type="button"
          className="figure-frame"
          onClick={(e) => open(e.currentTarget)}
          aria-label={`Enlarge ${label}`}
        >
          <img src={src} alt={alt} loading="lazy" onError={() => setFailed(true)} />
        </button>
      ) : (
        failed && <p className="figure-missing">The image of this figure could not be loaded.</p>
      )}

      {caption}

      <div className="figure-actions">
        {actions}
        {showImage && (
          <button type="button" className="tool-button" onClick={(e) => open(e.currentTarget)}>
            <Maximize2 size={16} aria-hidden="true" />
            Open full size
          </button>
        )}
        {more}
      </div>

      {showImage && (
        <dialog
          ref={dialogRef}
          className="lightbox"
          aria-label={label}
          onClose={() => returnRef.current?.focus()}
          onKeyDown={(e) => {
            if (e.key === "+" || e.key === "=") step(1);
            if (e.key === "-") step(-1);
          }}
        >
          <div className="lightbox-bar">
            <span className="lightbox-title">{label}</span>
            <div className="lightbox-controls">
              <button type="button" className="icon-button" aria-label="Zoom out" onClick={() => step(-1)} disabled={zoom === 0}>
                <ZoomOut size={18} aria-hidden="true" />
              </button>
              <span aria-live="polite" className="zoom-level">
                {Math.round(ZOOMS[zoom] * 100)}%
              </span>
              <button type="button" className="icon-button" aria-label="Zoom in" onClick={() => step(1)} disabled={zoom === ZOOMS.length - 1}>
                <ZoomIn size={18} aria-hidden="true" />
              </button>
              <button type="button" className="button-outline button-small" onClick={() => dialogRef.current?.close()}>
                Done
              </button>
            </div>
          </div>
          <div className="lightbox-stage" tabIndex={0} aria-label="Figure, scroll to pan">
            <img src={src} alt={alt} style={{ width: `${ZOOMS[zoom] * 100}%` }} />
          </div>
        </dialog>
      )}
    </>
  );
}
