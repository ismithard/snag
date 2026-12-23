import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { DealRow, SkeletonRows } from "../components/DealRow";
import { DealSheet, type ActionExtra, type FlipPatch } from "../components/DealSheet";
import { clearAction, fetchHistory, setAction, updateFlip } from "../lib/api";
import { useApp } from "../lib/app";
import { costs, expectedProfit, soldProfit, withLiveProfit } from "../lib/flip";
import { money } from "../lib/format";
import type { ActionKind, FeedItem } from "../lib/types";

export function Saved() {
  const app = useApp();
  const [view, setView] = useState<"saved" | "bought">("saved");
  // Rows are kept with the view they belong to, so switching tabs never shows (or totals) the other list.
  const [loaded, setLoaded] = useState<{ view: string; rows: FeedItem[] } | null>(null);
  const items = useMemo(
    () => (loaded?.view === view ? loaded.rows.map((r) => withLiveProfit(r, app.settings)) : null),
    [loaded, view, app.settings],
  );
  const viewRef = useRef(view);
  viewRef.current = view;
  const [open, setOpen] = useState<FeedItem | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      const rows = await fetchHistory(view);
      if (viewRef.current !== view) return; // the other tab was picked while this loaded
      setLoaded({ view, rows });
      setOpen((o) => (o ? (rows.find((r) => r.id === o.id) ?? o) : o));
      setError("");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, [view]);

  useEffect(() => {
    load();
  }, [load]);

  const act = async (item: FeedItem, action: ActionKind | null, extra?: ActionExtra) => {
    setOpen((o) => (o ? { ...o, action, ...(extra ?? {}) } : o));
    try {
      if (action) await setAction(item.id, app.userId, action, extra);
      else await clearAction(item.id, app.userId);
      if (action === "dismissed" || action === null) setOpen(null);
      if (action === "bought" && view === "saved") app.toast("Moved to Bought. Mark it sold there when it goes.");
      load();
    } catch {
      app.toast("Couldn't save that. Check your connection and try again.");
    }
  };

  const flip = async (item: FeedItem, patch: FlipPatch) => {
    setOpen((o) => (o ? { ...o, ...patch, sold_at: "sold_price" in patch ? (patch.sold_price == null ? null : new Date().toISOString()) : o.sold_at } : o));
    try {
      await updateFlip(item.id, app.userId, patch);
      if (patch.sold_price) {
        const p = soldProfit({ ...item, sold_price: patch.sold_price }, app.settings);
        app.toast(p !== null && p >= 0 ? "Sold. " + money(p, { sign: true }) + " profit, nice flip." : "Sold. Logged.");
      }
      load();
    } catch {
      app.toast("Couldn't save that. Check your connection and try again.");
    }
  };

  const ledger = useMemo(() => {
    const list = items ?? [];
    let spent = 0, revenue = 0, realised = 0, toCome = 0, sold = 0;
    for (const i of list) {
      const paid = i.paid ?? i.price + costs(i, app.settings).buyShip;
      spent += paid;
      if (i.sold_price != null) {
        sold += 1;
        revenue += i.sold_price;
        realised += soldProfit(i, app.settings) ?? 0;
      } else toCome += expectedProfit(i, app.settings) ?? 0;
    }
    return { spent, revenue, realised, toCome, sold, unsold: list.length - sold };
  }, [items, app.settings]);

  const savedTotal = (items ?? []).reduce((sum, i) => sum + Math.max(0, i.est_profit ?? 0), 0);

  return (
    <div className="screen">
      <header className="screen-head">
        <div>
          <h1 className="screen-title">{view === "saved" ? "Saved" : "Bought"}</h1>
          <p className="screen-sub">
            {items && items.length > 0
              ? view === "bought"
                ? ledger.unsold + " to sell, " + ledger.sold + " sold"
                : items.length + " saved, up to " + money(savedTotal) + " in profit if you buy them all"
              : " "}
          </p>
        </div>
      </header>
      <div className="segmented" role="group" aria-label="Show">
        <button aria-pressed={view === "saved"} onClick={() => setView("saved")}>
          Saved
        </button>
        <button aria-pressed={view === "bought"} onClick={() => setView("bought")}>
          Bought
        </button>
      </div>

      {view === "bought" && items && items.length > 0 && (
        <dl className="scoreboard" aria-label="Your flips">
          <div>
            <dt>Spent</dt>
            <dd className="num">{money(ledger.spent)}</dd>
          </div>
          <div>
            <dt>Sold for</dt>
            <dd className="num">{money(ledger.revenue)}</dd>
          </div>
          <div className="hero">
            <dt>Profit so far</dt>
            <dd className={"num " + (ledger.realised > 0 ? "gain" : ledger.realised < 0 ? "loss" : "")}>{money(ledger.realised, { sign: ledger.realised !== 0 })}</dd>
          </div>
          {ledger.unsold > 0 && <p className="scoreboard-foot">About {money(ledger.toCome)} more to come from the {ledger.unsold} still to sell.</p>}
        </dl>
      )}

      {error && (
        <div className="empty">
          <h2>Couldn't load your list</h2>
          <p>{error}</p>
          <button className="btn" onClick={load}>
            Try again
          </button>
        </div>
      )}
      {!error && items === null && <SkeletonRows n={4} />}
      {!error && items && items.length === 0 && (
        <div className="empty">
          <h2>{view === "saved" ? "Nothing saved yet" : "Nothing bought yet"}</h2>
          <p>
            {view === "saved"
              ? "Swipe a deal to the right to keep it here while you think about it."
              : "When you buy something, open it and tap Bought. Then log what it sells for and Snag keeps score."}
          </p>
        </div>
      )}
      {items && items.length > 0 && (
        <ul className="deal-list">
          {items.map((it) => (
            <DealRow
              key={it.id}
              item={it}
              hotAt={app.settings?.alert_threshold ?? 70}
              onOpen={setOpen}
              flip={
                view === "bought"
                  ? it.sold_price != null
                    ? { label: "sold", value: soldProfit(it, app.settings), sold: true }
                    : { label: heldFor(it.action_at), value: expectedProfit(it, app.settings), sold: false }
                  : undefined
              }
            />
          ))}
        </ul>
      )}
      {open && <DealSheet item={withLiveProfit(open, app.settings)} settings={app.settings} onClose={() => setOpen(null)} onAction={act} onFlip={flip} />}
    </div>
  );
}

/** How long an unsold flip has been sitting: stock that's been around a month wants a price cut. */
function heldFor(since: string | null): string {
  const days = since ? Math.floor((Date.now() - new Date(since).getTime()) / 86400_000) : 0;
  return days >= 1 ? "held " + days + "d" : "to sell";
}
