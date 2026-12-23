import { X } from "@phosphor-icons/react";
import { useEffect, useRef, type ReactNode } from "react";
import { createPortal } from "react-dom";

interface Props {
  title: string;
  onClose: () => void;
  children: ReactNode;
  hideTitle?: boolean;
  /** Extra header buttons, left of Close. */
  actions?: ReactNode;
}

/** Bottom sheet: scrim tap, Escape, or a downward drag on the grip closes it. */
export function Sheet({ title, onClose, children, hideTitle, actions }: Props) {
  const ref = useRef<HTMLDivElement>(null);
  const drag = useRef<{ y: number; dy: number } | null>(null);

  // Lock the screen behind while open (counted, in case a sheet opens from a sheet).
  useEffect(() => {
    const root = document.documentElement;
    const n = Number(root.dataset.sheets ?? 0) + 1;
    root.dataset.sheets = String(n);
    root.classList.add("sheet-open");
    return () => {
      const left = Number(root.dataset.sheets ?? 1) - 1;
      root.dataset.sheets = String(left);
      if (left <= 0) root.classList.remove("sheet-open");
    };
  }, []);

  useEffect(() => {
    const prev = document.activeElement as HTMLElement | null;
    ref.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      prev?.focus?.();
    };
  }, [onClose]);

  const onDown = (e: React.PointerEvent) => {
    drag.current = { y: e.clientY, dy: 0 };
    (e.target as HTMLElement).setPointerCapture(e.pointerId);
  };
  const onMove = (e: React.PointerEvent) => {
    if (!drag.current || !ref.current) return;
    drag.current.dy = Math.max(0, e.clientY - drag.current.y);
    ref.current.style.transform = "translateY(" + drag.current.dy + "px)";
  };
  const onUp = () => {
    if (!drag.current || !ref.current) return;
    const close = drag.current.dy > 90;
    ref.current.style.transition = "transform 200ms var(--ease)";
    ref.current.style.transform = close ? "translateY(100%)" : "";
    drag.current = null;
    if (close) setTimeout(onClose, 180);
    else setTimeout(() => ref.current && (ref.current.style.transition = ""), 220);
  };

  // Portal to <body>: inside the scrolling screen, iOS traps the sheet under the tab bar.
  return createPortal(
    <>
      <div className="scrim" onClick={onClose} aria-hidden="true" />
      <div className="sheet" role="dialog" aria-modal="true" aria-label={title} ref={ref} tabIndex={-1}>
        <div
          style={{ padding: "4px 0 8px", touchAction: "none", cursor: "grab" }}
          onPointerDown={onDown}
          onPointerMove={onMove}
          onPointerUp={onUp}
          onPointerCancel={onUp}
        >
          <div className="sheet-grip" />
        </div>
        <div className="sheet-head">
          <h2 className={hideTitle ? "visually-hidden" : undefined}>{title}</h2>
          {actions}
          <button className="icon-btn" onClick={onClose} aria-label="Close">
            <X size={22} />
          </button>
        </div>
        <div className="sheet-body">{children}</div>
      </div>
    </>,
    document.body,
  );
}
