import { BookmarkSimple, X } from "@phosphor-icons/react";
import { memo, useRef, useState } from "react";
import { askPrice, compactSize, money, shortAgo, shortReason, SITE_NAME, thumb } from "../lib/format";
import type { FeedItem } from "../lib/types";
import { Tag } from "./Tag";

interface Props {
  item: FeedItem;
  hotAt: number;
  onOpen: (item: FeedItem) => void;
  onSave?: (item: FeedItem) => void;
  onDismiss?: (item: FeedItem) => void;
  isNew?: boolean;
  /** Bought items show their flip status instead of the estimate. */
  flip?: { label: string; value: number | null; sold: boolean };
}

const COMMIT = 96;
const reduced = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

export const DealRow = memo(function DealRow({ item, hotAt, onOpen, onSave, onDismiss, isNew, flip }: Props) {
  const rowRef = useRef<HTMLButtonElement>(null);
  const underRef = useRef<HTMLDivElement>(null);
  const g = useRef<{ x: number; y: number; dx: number; mode: "none" | "h" | "v" } | null>(null);
  const swiped = useRef(false);
  const [swing, setSwing] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const swipeable = Boolean(onSave || onDismiss);
  const hot = item.deal_score >= hotAt && !item.signals.some((x) => x.startsWith("ai_")); // vetoed deals never alert

  const paint = (dx: number) => {
    const row = rowRef.current;
    const under = underRef.current;
    if (!row || !under) return;
    row.style.transform = dx ? "translateX(" + dx + "px)" : "";
    under.style.background = dx > 0 ? "var(--ink)" : dx < 0 ? "var(--sticker)" : "transparent";
    under.dataset.dir = dx > 0 ? "save" : dx < 0 ? "dismiss" : "";
  };

  const slideOut = (dir: 1 | -1, done: () => void) => {
    const row = rowRef.current;
    if (!row) return done();
    row.style.transition = "transform 220ms var(--ease)";
    row.style.transform = "translateX(" + dir * window.innerWidth + "px)";
    setTimeout(() => {
      setLeaving(true);
      done();
    }, 200);
  };

  const commit = (dir: 1 | -1) => {
    if (dir > 0 && onSave) {
      paint(0);
      if (reduced()) return slideOut(1, () => onSave(item));
      setSwing(true);
      setTimeout(() => slideOut(1, () => onSave(item)), 650);
    } else if (dir < 0 && onDismiss) {
      slideOut(-1, () => onDismiss(item));
    } else {
      paint(0);
    }
  };

  const down = (e: React.PointerEvent) => {
    if (!swipeable || e.pointerType === "mouse" && e.button !== 0) return;
    g.current = { x: e.clientX, y: e.clientY, dx: 0, mode: "none" };
    swiped.current = false;
    if (rowRef.current) rowRef.current.style.transition = "";
  };
  const move = (e: React.PointerEvent) => {
    const s = g.current;
    if (!s) return;
    const dx = e.clientX - s.x;
    const dy = e.clientY - s.y;
    if (s.mode === "none") {
      if (Math.abs(dx) > 10 && Math.abs(dx) > Math.abs(dy) * 1.3) {
        s.mode = "h";
        (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
      } else if (Math.abs(dy) > 10) {
        s.mode = "v";
      }
    }
    if (s.mode !== "h") return;
    let x = dx;
    if ((x > 0 && !onSave) || (x < 0 && !onDismiss)) x = x / 4;
    s.dx = x;
    swiped.current = true;
    paint(x);
  };
  const up = () => {
    const s = g.current;
    g.current = null;
    if (!s || s.mode !== "h") return;
    if (rowRef.current) rowRef.current.style.transition = "transform 200ms var(--ease)";
    if (s.dx > COMMIT && onSave) commit(1);
    else if (s.dx < -COMMIT && onDismiss) commit(-1);
    else paint(0);
  };

  if (leaving) return null;
  const reason = shortReason(item);
  const img = item.image_urls[0];

  return (
    <li className="deal-wrap">
      {swipeable && (
        <div className="deal-under" ref={underRef} aria-hidden="true">
          <span className="save">
            <BookmarkSimple size={20} weight="fill" /> Save
          </span>
          <span className="dismiss">
            Dismiss <X size={20} weight="bold" />
          </span>
        </div>
      )}
      <button
        ref={rowRef}
        className="deal"
        onPointerDown={down}
        onPointerMove={move}
        onPointerUp={up}
        onPointerCancel={up}
        onClick={() => {
          if (!swiped.current) onOpen(item);
        }}
        aria-label={
          (isNew ? "New: " : "") +
          item.title +
          (item.size ? ", size " + item.size : "") +
          ", " +
          askPrice(item) +
          (item.orig_price != null ? ", about " + money(item.price) : "") +
          (flip ? ", " + flip.label + " " + money(flip.value, { sign: true }) : ", estimated profit " + money(item.est_profit))
        }
      >
        <span className="deal-thumb">
          <img src={thumb(img)} alt="" loading="lazy" decoding="async" draggable={false} />
          <span className="tag-pos">
            <Tag score={item.deal_score} hot={hot} swing={swing} />
          </span>
        </span>
        <span className="deal-body">
          <span className="deal-title">{item.title}</span>
          <span className="deal-meta">
            {isNew && <span className="new-dot">New</span>}
            <span className={"site site-" + item.site}>{SITE_NAME[item.site]}</span>
            <span>{shortAgo(item.first_seen_at)}</span>
            {compactSize(item.size) && <span className="meta-size">{compactSize(item.size)}</span>}
            <span className="meta-label">{item.search_label}</span>
          </span>
          {reason && <span className="deal-reason">{reason}</span>}
        </span>
        {flip ? (
          <span className="deal-money">
            <span className="num deal-price">{money(item.paid ?? item.price)}</span>
            <span className={"num deal-profit " + ((flip.value ?? 0) >= 0 ? "gain" : "loss")}>{money(flip.value, { sign: true })}</span>
            <span className={"deal-comp" + (flip.sold ? " flip-sold" : "")}>{flip.label}</span>
          </span>
        ) : (
          <span className="deal-money">
            {item.prev_price !== null && item.prev_price > item.price && (
              <s className="num deal-was" aria-label={"was " + money(item.prev_price)}>{money(item.prev_price)}</s>
            )}
            <span className="num deal-price">{askPrice(item)}</span>
            {item.orig_price != null && <span className="num deal-usd">≈ {money(item.price)}</span>}
            <span className={"num deal-profit " + ((item.est_profit ?? 0) >= 0 ? "gain" : "loss")}>
              {money(item.est_profit, { sign: true })}
            </span>
            {item.comp_price !== null && <span className="deal-comp">sells ~{money(item.comp_price)}</span>}
          </span>
        )}
      </button>
    </li>
  );
});

export function SkeletonRows({ n = 6 }: { n?: number }) {
  return (
    <div aria-busy="true" aria-label="Loading deals">
      {Array.from({ length: n }, (_, i) => (
        <div className="skeleton-row" key={i}>
          <div className="skel" style={{ width: 88, height: 88 }} />
          <div style={{ display: "grid", gap: 8, alignContent: "start" }}>
            <div className="skel" style={{ height: 14, width: "90%" }} />
            <div className="skel" style={{ height: 14, width: "60%" }} />
            <div className="skel" style={{ height: 12, width: "40%" }} />
          </div>
          <div style={{ display: "grid", gap: 8, justifyItems: "end", alignContent: "start" }}>
            <div className="skel" style={{ height: 22, width: 52 }} />
            <div className="skel" style={{ height: 14, width: 40 }} />
          </div>
        </div>
      ))}
    </div>
  );
}
