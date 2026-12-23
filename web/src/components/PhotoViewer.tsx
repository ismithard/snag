import { X } from "@phosphor-icons/react";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

interface Props {
  photos: string[];
  start: number;
  onClose: () => void;
}

const ZOOM = 2.5;

/** Full-screen photos: swipe between them, double-tap to zoom into a tag or a flaw, tap X or Escape to close. */
export function PhotoViewer({ photos, start, onClose }: Props) {
  const track = useRef<HTMLDivElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  const [index, setIndex] = useState(start);
  const [zoomed, setZoomed] = useState<number | null>(null);
  const lastTap = useRef(0);

  useEffect(() => {
    const el = track.current;
    if (el) el.scrollLeft = start * el.clientWidth;
    closeRef.current?.focus();
    // Capture phase, so Escape closes the photos and not the deal sheet underneath.
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Tab") {
        // The close button is the only control: keep focus inside the viewer, off the sheet behind it.
        e.preventDefault();
        closeRef.current?.focus();
      } else if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
        const el = track.current;
        if (el) el.scrollBy({ left: (e.key === "ArrowRight" ? 1 : -1) * el.clientWidth, behavior: "smooth" });
      } else if (e.key === "Escape") {
        e.stopImmediatePropagation();
        onClose();
      }
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [start, onClose]);

  const onScroll = () => {
    const el = track.current;
    if (el && zoomed === null) setIndex(Math.round(el.scrollLeft / el.clientWidth));
  };

  const toggleZoom = (i: number, e: React.PointerEvent<HTMLDivElement>) => {
    const slide = e.currentTarget;
    if (zoomed === i) {
      setZoomed(null);
      return;
    }
    const r = slide.getBoundingClientRect();
    const fx = (e.clientX - r.left) / r.width;
    const fy = (e.clientY - r.top) / r.height;
    setZoomed(i);
    // After the zoomed layout applies, scroll so the tapped point stays under the finger.
    requestAnimationFrame(() => {
      slide.scrollLeft = fx * slide.scrollWidth - (e.clientX - r.left);
      slide.scrollTop = fy * slide.scrollHeight - (e.clientY - r.top);
    });
  };

  const onPointerUp = (i: number, e: React.PointerEvent<HTMLDivElement>) => {
    const now = e.timeStamp;
    if (now - lastTap.current < 300) {
      lastTap.current = 0;
      toggleZoom(i, e);
    } else lastTap.current = now;
  };

  return createPortal(
    <div className="viewer" role="dialog" aria-modal="true" aria-label="Photos">
      <div className="viewer-head">
        <span className="num" aria-live="polite">
          {index + 1} / {photos.length}
        </span>
        <span className="viewer-hint">{zoomed === null ? "Double-tap to zoom" : "Double-tap to zoom out"}</span>
        <button ref={closeRef} className="icon-btn" onClick={onClose} aria-label="Close photos">
          <X size={24} />
        </button>
      </div>
      <div className={"viewer-track" + (zoomed !== null ? " is-zoomed" : "")} ref={track} onScroll={onScroll}>
        {photos.map((src, i) => (
          <div
            key={src + i}
            className={"viewer-slide" + (zoomed === i ? " zoomed" : "")}
            onPointerUp={(e) => onPointerUp(i, e)}
            style={zoomed === i ? ({ "--zoom": ZOOM } as React.CSSProperties) : undefined}
          >
            <img src={src} alt={"Photo " + (i + 1) + " of " + photos.length} draggable={false} />
          </div>
        ))}
      </div>
    </div>,
    document.body,
  );
}
