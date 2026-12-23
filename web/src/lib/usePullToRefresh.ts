import { useEffect, useRef } from "react";

const TRIGGER = 64; // px of (damped) pull that triggers a refresh

/**
 * Pull-to-refresh for a scrolling element. Home Screen web apps on iOS don't get Safari's,
 * and people pull anyway. Styles are written straight to the DOM so a pull doesn't re-render the list.
 */
export function usePullToRefresh(onRefresh: () => Promise<unknown>) {
  const scrollRef = useRef<HTMLDivElement>(null);
  const barRef = useRef<HTMLDivElement>(null);
  const cb = useRef(onRefresh);
  cb.current = onRefresh;

  useEffect(() => {
    const el = scrollRef.current;
    const bar = barRef.current;
    if (!el || !bar) return;
    let x0 = 0, y0: number | null = null, pull = 0, busy = false;

    const paint = (h: number, state: "idle" | "pull" | "ready" | "busy") => {
      bar.style.height = h + "px";
      bar.dataset.state = state;
    };
    const start = (e: TouchEvent) => {
      if (busy || el.scrollTop > 0 || document.documentElement.classList.contains("sheet-open")) return;
      y0 = e.touches[0].clientY;
      x0 = e.touches[0].clientX;
      pull = 0;
      bar.style.transition = "";
    };
    const move = (e: TouchEvent) => {
      if (y0 === null) return;
      const dy = e.touches[0].clientY - y0;
      const dx = e.touches[0].clientX - x0;
      if (dy <= 0 || Math.abs(dx) > dy) {
        if (pull === 0) y0 = null; // a scroll up or a sideways swipe: not ours
        return;
      }
      if (e.cancelable) e.preventDefault();
      pull = Math.min(110, dy * 0.45);
      paint(pull, pull >= TRIGGER ? "ready" : "pull");
    };
    const end = async () => {
      if (y0 === null) return;
      y0 = null;
      bar.style.transition = "height 220ms var(--ease)";
      if (pull >= TRIGGER) {
        busy = true;
        paint(48, "busy");
        try {
          await cb.current();
        } finally {
          busy = false;
          paint(0, "idle");
        }
      } else paint(0, "idle");
      pull = 0;
    };
    el.addEventListener("touchstart", start, { passive: true });
    el.addEventListener("touchmove", move, { passive: false });
    el.addEventListener("touchend", end);
    el.addEventListener("touchcancel", end);
    return () => {
      el.removeEventListener("touchstart", start);
      el.removeEventListener("touchmove", move);
      el.removeEventListener("touchend", end);
      el.removeEventListener("touchcancel", end);
    };
  }, []);

  return { scrollRef, barRef };
}
