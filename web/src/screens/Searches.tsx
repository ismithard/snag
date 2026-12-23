import { NumberInput } from "../components/NumberInput";
import { ArrowSquareOut, Plus } from "@phosphor-icons/react";
import { useEffect, useState } from "react";
import { Sheet } from "../components/Sheet";
import { deleteSearch, fetchSearchStats, saveSearch } from "../lib/api";
import { useApp } from "../lib/app";
import { BUYER_PAYS } from "../lib/flip";
import { ago, CATEGORY_NAME, money } from "../lib/format";
import type { Category, SavedSearch, SearchStats, Settings } from "../lib/types";

const BLANK: Omit<SavedSearch, "id" | "user_id" | "created_at"> = {
  label: "",
  brand: "",
  keywords: "",
  exclude_keywords: "",
  size: "",
  category: "tops",
  max_price: 40,
  min_profit: 10,
  active: true,
};

function depopUrl(s: { brand: string; keywords: string; max_price: number }) {
  const q = encodeURIComponent((s.brand + " " + s.keywords).trim()).replace(/%20/g, "+");
  return "https://www.depop.com/search/?q=" + q + "&priceMax=" + Math.round(s.max_price);
}

/** One-tap starting points for a new search: brands resellers commonly flip, with sane price ceilings. */
const QUICK: { label: string; brand: string; keywords: string; category: Category; max_price: number; min_profit: number; exclude_keywords?: string }[] = [
  { label: "The North Face Nuptse", brand: "The North Face", keywords: "nuptse 700", category: "outerwear", max_price: 90, min_profit: 30, exclude_keywords: "kids, toddler" },
  { label: "Carhartt WIP", brand: "Carhartt WIP", keywords: "", category: "tops", max_price: 35, min_profit: 15 },
  { label: "Lululemon", brand: "Lululemon", keywords: "", category: "tops", max_price: 30, min_profit: 12, exclude_keywords: "kids" },
  { label: "Vintage band tees", brand: "", keywords: "vintage band tee single stitch", category: "tops", max_price: 25, min_profit: 15 },
  { label: "Harley-Davidson tees", brand: "Harley Davidson", keywords: "vintage t-shirt", category: "tops", max_price: 25, min_profit: 12 },
  { label: "Dr. Martens", brand: "Dr. Martens", keywords: "boots", category: "shoes", max_price: 50, min_profit: 25, exclude_keywords: "kids" },
  { label: "Coach bags", brand: "Coach", keywords: "vintage bag", category: "accessories", max_price: 45, min_profit: 20 },
  { label: "Supreme", brand: "Supreme", keywords: "", category: "tops", max_price: 60, min_profit: 25, exclude_keywords: "sticker, kids" },
];

const SOLD_FACTOR = 0.85; // the scanner's default active->sold discount (job/config.py), until a search has sold data
const soldFactor = (st: SearchStats | undefined | null) => st?.comp_factor ?? SOLD_FACTOR;

/** The highest buy price that still clears the search's minimum profit, from its market median. */
function buyCeiling(median: number, s: Partial<SavedSearch>, settings: Settings | null, factor = SOLD_FACTOR): number {
  const resale = median * factor;
  const fee = settings?.fee_pct ?? 13;
  const ship = settings?.shipping_estimates?.[s.category ?? "tops"] ?? 8;
  const shipOut = BUYER_PAYS.includes(settings?.resale_platform ?? "ebay") ? 0 : ship; // Poshmark/Depop buyers pay it
  return Math.floor(resale - resale * (fee / 100) - ship - shipOut - (s.min_profit ?? 0));
}

function statLine(
  st: SearchStats | undefined,
  s: SavedSearch,
  settings: Settings | null,
): { text: string; tone: "" | " live" | " stuck" } {
  const parts: string[] = [];
  if (st?.comp_median) parts.push("resells ~" + money(st.comp_median * soldFactor(st)));
  if (st && st.deals_7d > 0) {
    parts.push(st.deals_7d + (st.deals_7d === 1 ? " deal" : " deals") + " this week");
    return { text: parts.join(" · "), tone: " live" };
  }
  // No deals lately: say why, from what the last scan saw, so it's clear what to loosen.
  const scan = s.last_scan;
  let tone: "" | " stuck" = "";
  const ceiling = st?.comp_median ? buyCeiling(st.comp_median, s, settings, soldFactor(st)) : null;
  if (s.active && ceiling !== null && ceiling < 5) {
    // Even a near-free find wouldn't clear their minimum after fees and shipping both ways.
    parts.push("resale too low for " + money(s.min_profit) + " profit");
    tone = " stuck";
  } else if (s.active && scan) {
    const cap = money(s.max_price);
    if (scan.under_max === 0) {
      parts.push("nothing listed under " + cap + " right now");
      tone = " stuck";
    } else if (scan.matched === 0) {
      parts.push(scan.under_max + " under " + cap + ", none " + (s.size ? "in size " + s.size : "past your filters"));
      tone = " stuck";
    } else if (st?.last_found_at) parts.push("last deal " + ago(st.last_found_at));
    else parts.push(scan.matched + " listed under " + cap + ", none a flip yet");
  } else if (st?.last_found_at) parts.push("last deal " + ago(st.last_found_at));
  else if (s.active) parts.push("no deals yet");
  return { text: parts.join(" · "), tone };
}

export function Searches() {
  const app = useApp();
  const [editing, setEditing] = useState<Partial<SavedSearch> | null>(null);
  const [stats, setStats] = useState<Record<string, SearchStats>>({});
  useEffect(() => {
    fetchSearchStats().then(setStats).catch(() => undefined);
  }, [app.searches]);

  const toggle = async (s: SavedSearch) => {
    try {
      await saveSearch({ id: s.id, user_id: app.userId, active: !s.active });
      await app.reloadSearches();
      app.toast(s.active ? "Paused " + s.label : "Resumed " + s.label);
    } catch {
      app.toast("Couldn't update that search. Try again.");
    }
  };

  const active = app.searches.filter((s) => s.active).length;

  return (
    <div className="screen">
      <header className="screen-head">
        <div>
          <h1 className="screen-title">Searches</h1>
          <p className="screen-sub">
            {active} of {app.searches.length} running every hour
          </p>
        </div>
        <button className="btn btn-primary" onClick={() => setEditing({ ...BLANK })}>
          <Plus size={18} weight="bold" /> New
        </button>
      </header>

      {app.searches.length === 0 ? (
        <div className="empty">
          <h2>No searches yet</h2>
          <p>Add a brand and a price ceiling, and Snag will start watching for it at the next hourly scan.</p>
          <button className="btn btn-primary" onClick={() => setEditing({ ...BLANK })}>
            Add a search
          </button>
        </div>
      ) : (
        <div className="group" style={{ marginTop: 12 }}>
          {app.searches.map((s) => (
            <div className={"group-row" + (s.active ? "" : " paused")} key={s.id}>
              <button
                className="grow"
                style={{ border: 0, background: "none", textAlign: "left", padding: 0, minHeight: 44 }}
                onClick={() => setEditing(s)}
              >
                <div className="title">{s.label}</div>
                <div className="sub">
                  {[s.brand, s.keywords, s.size ? "size " + s.size : ""].filter(Boolean).join(", ")}, up to{" "}
                  {money(s.max_price)}
                </div>
                {(() => {
                  const line = statLine(stats[s.id], s, app.settings);
                  return line.text && <div className={"stat" + line.tone}>{line.text}</div>;
                })()}
              </button>
              <label className="switch">
                <input type="checkbox" aria-label={"Run " + s.label + " every hour"} checked={s.active} onChange={() => toggle(s)} />
                <span />
              </label>
            </div>
          ))}
        </div>
      )}
      <p className="group-note">
        Depop blocks automatic scanning, so it isn't included. Open any search to check Depop by hand.
      </p>

      {editing && <SearchSheet initial={editing} stats={editing.id ? stats[editing.id] : undefined} onClose={() => setEditing(null)} />}
    </div>
  );
}

function SearchSheet({ initial, stats, onClose }: { initial: Partial<SavedSearch>; stats?: SearchStats; onClose: () => void }) {
  const app = useApp();
  const [s, setS] = useState<Partial<SavedSearch>>(initial);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const isNew = !initial.id;
  const ceiling = stats?.comp_median ? buyCeiling(stats.comp_median, s, app.settings, soldFactor(stats)) : null;
  // When the minimum squeezes the buy price to almost nothing, offer the minimum that leaves room to buy at ~60% of max.
  const easier = (() => {
    if (ceiling === null || !stats?.comp_median || !s.max_price || ceiling >= s.max_price * 0.3) return null;
    const room = buyCeiling(stats.comp_median, { ...s, min_profit: 0 }, app.settings, soldFactor(stats)) - s.max_price * 0.6;
    const suggest = Math.floor(room / 5) * 5;
    return suggest >= 5 && suggest < (s.min_profit ?? 0) ? suggest : null;
  })();
  const set = <K extends keyof SavedSearch>(k: K, v: SavedSearch[K]) => setS((cur) => ({ ...cur, [k]: v }));
  const notClothing = s.category === "other";

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!s.brand?.trim() && !s.keywords?.trim()) return setError("Add a brand or some keywords, for example Carhartt.");
    if (!s.max_price || s.max_price <= 0) return setError("Set the most you'd pay, in dollars.");
    setBusy(true);
    try {
      await saveSearch({
        ...s,
        user_id: app.userId,
        label: (s.label?.trim() || (s.brand + " " + (s.keywords ?? "")).trim()).slice(0, 60),
        brand: (s.brand ?? "").trim(),
        keywords: (s.keywords ?? "").trim(),
        exclude_keywords: (s.exclude_keywords ?? "").trim(),
        size: (s.size ?? "").trim(),
        min_profit: s.min_profit ?? 0,
      });
      await app.reloadSearches();
      app.toast(isNew ? "Search added. It runs at the next hourly scan." : "Search saved");
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setBusy(false);
    }
  };

  const remove = async () => {
    if (!initial.id) return;
    setBusy(true);
    try {
      await deleteSearch(initial.id);
      await app.reloadSearches();
      app.toast("Deleted " + initial.label);
      onClose();
    } catch {
      setError("Couldn't delete it. Try again.");
      setBusy(false);
    }
  };

  return (
    <Sheet title={isNew ? "New search" : "Edit search"} onClose={onClose}>
      <form className="form" onSubmit={submit}>
        {isNew && !s.brand && !s.keywords && (
          <div className="field">
            <span className="label">Start from</span>
            <div className="chips quick" role="group" aria-label="Start from a common search">
              {QUICK.filter((q) => !app.searches.some((x) => x.label === q.label)).map((q) => (
                <button key={q.label} type="button" onClick={() => setS((cur) => ({ ...cur, ...q, exclude_keywords: q.exclude_keywords ?? "" }))}>
                  {q.label}
                </button>
              ))}
            </div>
          </div>
        )}
        <div className="field">
          <label htmlFor="brand">Brand</label>
          <input id="brand" className="input" value={s.brand ?? ""} onChange={(e) => set("brand", e.target.value)} placeholder="Carhartt" />
        </div>
        <div className="field">
          <label htmlFor="kw">Keywords</label>
          <input id="kw" className="input" value={s.keywords ?? ""} onChange={(e) => set("keywords", e.target.value)} placeholder={s.category === "other" ? "case iphone 15 pro max" : "detroit jacket"} />
        </div>
        <div className="field">
          <label htmlFor="ex">Leave out listings that mention</label>
          <input id="ex" className="input" value={s.exclude_keywords ?? ""} onChange={(e) => set("exclude_keywords", e.target.value)} placeholder="kids, toddler" />
          <span className="hint">Separate words with commas. Fakes and bundles are always left out.</span>
        </div>
        <div className={notClothing ? "field" : "form-2"}>
          {!notClothing && (
            <div className="field">
              <label htmlFor="size">Size</label>
              <input id="size" className="input" value={s.size ?? ""} onChange={(e) => set("size", e.target.value)} placeholder="Any, or M, L"
                autoCapitalize="characters" autoCorrect="off" spellCheck={false} />
            </div>
          )}
          <div className="field">
            <label htmlFor="cat">Type</label>
            <select
              id="cat"
              className="input"
              value={s.category ?? "tops"}
              onChange={(e) => {
                const category = e.target.value as Category;
                // sizes mean nothing for a phone case: the model goes in the keywords instead
                setS((cur) => ({ ...cur, category, ...(category === "other" ? { size: "" } : {}) }));
              }}
            >
              {(Object.keys(CATEGORY_NAME) as Category[]).map((c) => (
                <option key={c} value={c}>
                  {CATEGORY_NAME[c]}
                </option>
              ))}
            </select>
            {notClothing && (
              <span className="hint">Phone cases, homeware, anything else. Searches all of eBay, not just clothing. Put the exact model in Keywords (iPhone 15 Pro Max).</span>
            )}
          </div>
        </div>
        <div className="form-2">
          <div className="field">
            <label htmlFor="max">Most you'd pay</label>
            <div className="input-money">
              <span>$</span>
              <NumberInput id="max" className="input" value={s.max_price} onChange={(n) => setS((cur) => ({ ...cur, max_price: n ?? undefined }))} />
            </div>
          </div>
          <div className="field">
            <label htmlFor="minp">Least profit worth it</label>
            <div className="input-money">
              <span>$</span>
              <NumberInput id="minp" className="input" value={s.min_profit} onChange={(n) => setS((cur) => ({ ...cur, min_profit: n ?? undefined }))} />
            </div>
          </div>
        </div>
        {ceiling !== null && stats?.comp_median && (
          <p className="market-note">
            Similar listings resell for about <strong>{money(stats.comp_median * soldFactor(stats))}</strong>
            {stats.comp_sample ? " (from " + stats.comp_sample + " " + (stats.comp_source === "ebay" ? "eBay" : "Poshmark") + " listings)" : ""}.{" "}
            {ceiling <= 0
              ? "At that price nothing here can make " + money(s.min_profit ?? 0) + " profit. Try a lower minimum."
              : (s.max_price ?? 0) > ceiling
                ? "To make " + money(s.min_profit ?? 0) + " you'd need to buy under about " + money(ceiling) + ", so that's where deals will come from."
                : "Buying at up to " + money(s.max_price) + " leaves room for your " + money(s.min_profit ?? 0) + " minimum."}
            {easier !== null && (
              <button type="button" className="link-btn note-fix" onClick={() => setS((cur) => ({ ...cur, min_profit: easier }))}>
                Use a {money(easier)} minimum instead
              </button>
            )}
          </p>
        )}
        <div className="field">
          <label htmlFor="label">Name</label>
          <input id="label" className="input" value={s.label ?? ""} onChange={(e) => set("label", e.target.value)} placeholder={((s.brand ?? "") + " " + (s.keywords ?? "")).trim() || "Shown in your feed"} />
        </div>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <button className="btn btn-primary btn-block" type="submit" disabled={busy}>
          {isNew ? "Add search" : "Save changes"}
        </button>
        {s.brand && (
          <a className="btn btn-block" href={depopUrl({ brand: s.brand, keywords: s.keywords ?? "", max_price: s.max_price ?? 0 })} target="_blank" rel="noopener noreferrer">
            Check Depop by hand <ArrowSquareOut size={18} />
          </a>
        )}
        {!isNew && !confirmDelete && (
          <button className="btn btn-danger btn-block" type="button" onClick={() => setConfirmDelete(true)} disabled={busy}>
            Delete search
          </button>
        )}
        {!isNew && confirmDelete && (
          <div className="confirm" role="alert">
            <p>
              Deleting also removes the deals it found, including any you saved or bought. Pausing keeps them and just stops
              the scanning.
            </p>
            <div className="form-2">
              <button
                className="btn"
                type="button"
                disabled={busy}
                onClick={async () => {
                  setBusy(true);
                  try {
                    await saveSearch({ id: initial.id, user_id: app.userId, active: false });
                    await app.reloadSearches();
                    app.toast("Paused " + initial.label);
                    onClose();
                  } catch {
                    setError("Couldn't pause it. Try again.");
                    setBusy(false);
                  }
                }}
              >
                Pause instead
              </button>
              <button className="btn btn-danger" type="button" onClick={remove} disabled={busy}>
                Delete
              </button>
            </div>
          </div>
        )}
      </form>
    </Sheet>
  );
}
