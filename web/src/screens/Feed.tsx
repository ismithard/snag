import { ArrowClockwise, BellSimpleRinging, CaretDown, WarningCircle, X } from "@phosphor-icons/react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { DealRow, SkeletonRows } from "../components/DealRow";
import { DealSheet, type ActionExtra } from "../components/DealSheet";
import { clearAction, fetchFeed, fetchLastRun, fetchListing, setAction, UK_BUYER_SITES, type FeedSort } from "../lib/api";
import { useApp } from "../lib/app";
import { ago, SITE_NAME } from "../lib/format";
import { clearBadge, pushState } from "../lib/push";
import { usePullToRefresh } from "../lib/usePullToRefresh";
import { withLiveProfit } from "../lib/flip";
import type { ActionKind, FeedItem, JobRun, Site } from "../lib/types";

const SORTS: { id: FeedSort; label: string }[] = [
  { id: "best", label: "Best deals" },
  { id: "profit", label: "Most profit" },
  { id: "newest", label: "Newest" },
];

export function Feed() {
  const app = useApp();
  const [sort, setSort] = useState<FeedSort>("best");
  // UK buyers get one tab per site; everyone else sees a single list.
  const ukBuyer = Boolean(app.settings?.uk_buying);
  const [tab, setTab] = useState<Site>(() => UK_BUYER_SITES.find((s) => s.id === localStorage.getItem("snag-feed-tab"))?.id ?? "ebay_uk");
  // Last feed shown, kept on the phone so opening the app paints deals instantly while it refreshes.
  const cacheKey = "snag-feed:" + app.userId + ":" + sort;
  const [items, setItems] = useState<FeedItem[] | null>(() => readCache(cacheKey));
  const [error, setError] = useState("");
  const [open, setOpen] = useState<FeedItem | null>(null);
  const [run, setRun] = useState<JobRun | null>(null);
  const [pushOff, setPushOff] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [only, setOnly] = useState<string | null>(null);
  const [hint, setHint] = useState(() => localStorage.getItem("snag-hint") !== "done");
  const hideHint = useCallback(() => {
    localStorage.setItem("snag-hint", "done");
    setHint(false);
  }, []);
  // Anything found after the last time the feed was looked at gets a "new" mark this session.
  const [lastSeen] = useState(() => Number(localStorage.getItem("snag-last-seen") ?? 0) || Date.now());

  const load = useCallback(async () => {
    setRefreshing(true);
    try {
      const [feed, last] = await Promise.all([fetchFeed(sort, ukBuyer ? UK_BUYER_SITES.map((s) => s.id) : undefined), fetchLastRun()]);
      setItems(feed);
      writeCache(cacheKey, feed);
      setRun(last);
      setError("");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setRefreshing(false);
    }
  }, [sort, cacheKey, ukBuyer]);

  useEffect(() => {
    load();
    const onVis = () => {
      if (document.visibilityState === "visible") {
        load();
        clearBadge();
      } else localStorage.setItem("snag-last-seen", String(Date.now()));
    };
    clearBadge();
    document.addEventListener("visibilitychange", onVis);
    return () => {
      document.removeEventListener("visibilitychange", onVis);
      localStorage.setItem("snag-last-seen", String(Date.now()));
    };
  }, [load]);

  useEffect(() => {
    if (localStorage.getItem("snag-push-banner") === "hidden") return;
    pushState().then((s) => setPushOff(s === "off" || s === "needs-install"));
  }, []);

  // Deep link from a notification: /?listing=<id>
  useEffect(() => {
    const id = new URLSearchParams(location.search).get("listing");
    if (!id) return;
    fetchListing(id).then((it) => it && setOpen(withLiveProfit(it, app.settings))).catch(() => undefined);
    history.replaceState(null, "", "/");
  }, []);

  const act = useCallback(
    async (item: FeedItem, action: ActionKind | null, extra?: ActionExtra) => {
      setItems((cur) => (cur ? cur.filter((x) => x.id !== item.id || action === null) : cur));
      setOpen((o) => (o && o.id === item.id ? (action === "dismissed" || action === "bought" ? null : { ...o, action }) : o));
      try {
        if (action) await setAction(item.id, app.userId, action, extra);
        else await clearAction(item.id, app.userId);
        const word = action === "saved" ? "Saved" : action === "bought" ? "Moved to Bought" : action === "dismissed" ? "Dismissed" : "";
        if (word)
          app.toast(word, async () => {
            await clearAction(item.id, app.userId);
            load();
          });
      } catch (e) {
        app.toast("Couldn't save that. Check your connection and try again.");
        load();
        void e;
      }
    },
    [app, load],
  );

  const { scrollRef, barRef } = usePullToRefresh(load);
  const onOpen = useCallback((it: FeedItem) => setOpen(it), []);
  const onSave = useCallback((it: FeedItem) => (hideHint(), act(it, "saved")), [act, hideHint]);
  const onDismiss = useCallback((it: FeedItem) => (hideHint(), act(it, "dismissed")), [act, hideHint]);

  const hotAt = app.settings?.alert_threshold ?? 70;
  const failing = useMemo(() => {
    const sites = run?.summary?.sites ?? {};
    return (Object.entries(sites) as [Site, { ok: number; failed: number; error: string | null }][])
      .filter(([s, v]) => s !== "depop" && (s !== "ebay_uk" || ukBuyer) && v.failed > 0 && v.ok === 0)
      .map(([s]) => SITE_NAME[s]);
  }, [run, ukBuyer]);
  const activeSearches = app.searches.filter((s) => s.active).length;
  const staleHours = run?.finished_at ? Math.floor((Date.now() - new Date(run.finished_at).getTime()) / 3600_000) : 0;

  // Likely fakes are kept out of the list (they never alert either); say how many.
  const all = useMemo(() => {
    const live = (items ?? []).filter((i) => !i.signals.includes("ai_suspect")).map((i) => withLiveProfit(i, app.settings));
    return sort === "profit" ? live.sort((a, b) => (b.est_profit ?? -1e9) - (a.est_profit ?? -1e9)) : live;
  }, [items, app.settings, sort]);
  const inTab = useCallback((i: FeedItem) => !ukBuyer || i.site === tab, [ukBuyer, tab]);
  const visible = useMemo(() => all.filter(inTab), [all, inTab]);
  const hiddenFakes = (items ?? []).filter(inTab).length - visible.length;
  const chips = useMemo(() => {
    const m = new Map<string, { id: string; label: string; n: number }>();
    for (const i of visible) {
      const c = m.get(i.search_id) ?? { id: i.search_id, label: i.search_label, n: 0 };
      c.n += 1;
      m.set(i.search_id, c);
    }
    return [...m.values()].sort((a, b) => b.n - a.n);
  }, [visible]);
  const shown = only && chips.some((c) => c.id === only) ? visible.filter((i) => i.search_id === only) : visible;
  // New to them: first seen, or cut in price, since they last looked.
  const isNew = (i: FeedItem) =>
    Math.max(new Date(i.first_seen_at).getTime(), i.price_dropped_at ? new Date(i.price_dropped_at).getTime() : 0) > lastSeen;
  const newCount = all.filter(isNew).length;
  const scanned = Object.values(run?.summary?.sites ?? {}).reduce((n, v) => n + (v?.fetched ?? 0), 0);

  return (
    <div className="screen" ref={scrollRef}>
      <div className="pull" ref={barRef} aria-hidden="true">
        <ArrowClockwise size={18} weight="bold" />
      </div>
      <header className="screen-head">
        <div>
          <h1 className="screen-title">Deals</h1>
          <p className="screen-sub">
            {run?.finished_at ? "Last scan " + ago(run.finished_at) : "First scan runs within the hour"}
            {newCount > 0 && <span className="new-count"> · {newCount} new</span>}
          </p>
        </div>
        <button className="icon-btn" onClick={load} aria-label="Refresh" disabled={refreshing}>
          <ArrowClockwise size={22} style={refreshing ? { animation: "spin 900ms linear infinite" } : undefined} />
        </button>
      </header>

      {pushOff && (
        <div className="banner" style={{ padding: 0, alignItems: "stretch" }}>
          <button
            style={{ flex: 1, display: "flex", gap: 10, padding: "12px 0 12px 14px", border: 0, background: "none", textAlign: "left" }}
            onClick={() => app.goTo("settings")}
          >
            <BellSimpleRinging size={20} style={{ flex: "none", marginTop: 1 }} />
            <span>
              <strong>Turn on alerts</strong> to hear about great deals first.
            </span>
          </button>
          <button
            className="icon-btn"
            aria-label="Hide this reminder"
            onClick={() => {
              localStorage.setItem("snag-push-banner", "hidden");
              setPushOff(false);
            }}
          >
            <X size={18} />
          </button>
        </div>
      )}
      {staleHours >= 3 && (
        <div className="banner" role="status">
          <WarningCircle size={20} className="loss" />
          <span>
            No scan for {staleHours} hours, so new listings aren't coming in. If this lasts, let Ieuan know.
          </span>
        </div>
      )}
      {failing.length > 0 && (
        <div className="banner" role="status">
          <WarningCircle size={20} className="loss" />
          <span>{failing.join(" and ")} didn't answer on the last scan. Snag will try again next hour.</span>
        </div>
      )}


      {error && (
        <div className="empty">
          <h2>Couldn't load deals</h2>
          <p>{error}</p>
          <button className="btn" onClick={load}>
            Try again
          </button>
        </div>
      )}
      {!error && items === null && <SkeletonRows />}
      {ukBuyer && (
        <div className="segmented" role="group" aria-label="Site">
          {UK_BUYER_SITES.map((s) => (
            <button
              key={s.id}
              aria-pressed={tab === s.id}
              onClick={() => {
                setTab(s.id);
                localStorage.setItem("snag-feed-tab", s.id);
              }}
            >
              {s.label} <span className="num">{all.filter((i) => i.site === s.id).length}</span>
            </button>
          ))}
        </div>
      )}
      <div className="chips" role="group" aria-label="Sort and filter deals">
        <label className="sort-pill">
          <span className="visually-hidden">Sort by</span>
          <select value={sort} onChange={(e) => setSort(e.target.value as FeedSort)}>
            {SORTS.map((o) => (
              <option key={o.id} value={o.id}>
                {o.label}
              </option>
            ))}
          </select>
          <CaretDown size={14} weight="bold" aria-hidden="true" />
        </label>
        {chips.length > 1 && (
          <>
            <span className="chips-rule" aria-hidden="true" />
            <button aria-pressed={!only} onClick={() => setOnly(null)}>
              All <span className="num">{visible.length}</span>
            </button>
            {chips.map((c) => (
              <button key={c.id} aria-pressed={only === c.id} onClick={() => setOnly(only === c.id ? null : c.id)}>
                {c.label} <span className="num">{c.n}</span>
              </button>
            ))}
          </>
        )}
      </div>

      {!error && items !== null && visible.length === 0 && (
        <div className="empty">
          <h2>{ukBuyer ? "No " + UK_BUYER_SITES.find((s) => s.id === tab)?.label + " deals right now" : "No deals right now"}</h2>
          <p>
            {scanned > 0
              ? "The last scan looked at " + scanned + " new listings across your " + activeSearches + " searches. None were cheap enough to flip yet."
              : "Snag checks " + (ukBuyer ? "eBay UK, eBay US" : "eBay") + " and Poshmark every hour for your " + activeSearches + " active searches. Anything worth flipping shows up here."}
          </p>
          <button className="btn" onClick={() => app.goTo("searches")}>
            Review searches
          </button>
        </div>
      )}
      {hint && shown.length > 0 && (
        <div className="swipe-hint" role="note">
          <span>
            <strong>Swipe right</strong> to save, <strong>left</strong> to dismiss. Tap a deal for photos and the profit maths.
          </span>
          <button className="icon-btn" aria-label="Got it" onClick={hideHint}>
            <X size={18} />
          </button>
        </div>
      )}
      {shown.length > 0 && (
        <ul className="deal-list">
          {shown.map((it) => (
            <DealRow
              key={it.id}
              item={it}
              hotAt={hotAt}
              isNew={isNew(it)}
              onOpen={onOpen}
              onSave={onSave}
              onDismiss={onDismiss}
            />
          ))}
        </ul>
      )}
      {hiddenFakes > 0 && (
        <p className="group-note" style={{ textAlign: "center", marginTop: 16 }}>
          {hiddenFakes === 1 ? "1 listing that looked fake is hidden." : hiddenFakes + " listings that looked fake are hidden."}
        </p>
      )}

      {open && <DealSheet item={withLiveProfit(open, app.settings)} settings={app.settings} onClose={() => setOpen(null)} onAction={act} />}
    </div>
  );
}

function readCache(key: string): FeedItem[] | null {
  try {
    const raw = localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as FeedItem[]) : null;
  } catch {
    return null;
  }
}

function writeCache(key: string, feed: FeedItem[]) {
  const n: Partial<Record<Site, number>> = {}; // the top 40 of each site
  try {
    localStorage.setItem(key, JSON.stringify(feed.filter((it) => (n[it.site] = (n[it.site] ?? 0) + 1) <= 40)));
  } catch {
    /* storage full or private mode: the cache is only a nicety */
  }
}
