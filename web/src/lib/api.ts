import { supabase } from "./supabase";
import type { ActionKind, FeedItem, JobRun, SavedSearch, SearchStats, Settings, Site } from "./types";

const num = (v: unknown) => (v === null || v === undefined ? null : Number(v));

function normalise(r: Record<string, unknown>): FeedItem {
  return {
    ...(r as unknown as FeedItem),
    price: Number(r.price),
    shipping_cost: num(r.shipping_cost),
    comp_price: num(r.comp_price),
    est_profit: num(r.est_profit),
    discount_pct: num(r.discount_pct),
    seller_rating: num(r.seller_rating),
    paid: num(r.paid),
    sold_price: num(r.sold_price),
    prev_price: num(r.prev_price),
    comp_sample: num(r.comp_sample),
    comp_low: num(r.comp_low),
    comp_high: num(r.comp_high),
    comp_factor: num(r.comp_factor),
    orig_price: num(r.orig_price),
    image_urls: (r.image_urls as string[]) ?? [],
    signals: (r.signals as string[]) ?? [],
  };
}

export type FeedSort = "best" | "newest" | "profit";

/** The tabs of a UK buyer's Deals, in order. */
export const UK_BUYER_SITES: { id: Site; label: string }[] = [
  { id: "ebay_uk", label: "UK eBay" },
  { id: "ebay", label: "US eBay" },
  { id: "poshmark", label: "Poshmark" },
];

/** With `sites`, each site gets its own share of rows, so a busy one can't push the others out of the feed. */
export async function fetchFeed(sort: FeedSort, sites?: Site[]): Promise<FeedItem[]> {
  if (!sites) return fetchFeedRows(sort);
  return (await Promise.all(sites.map((s) => fetchFeedRows(sort, s)))).flat();
}

async function fetchFeedRows(sort: FeedSort, site?: Site): Promise<FeedItem[]> {
  const since = new Date(Date.now() - 14 * 86400_000).toISOString();
  const col = sort === "best" ? "deal_score" : sort === "newest" ? "first_seen_at" : "est_profit";
  let q = supabase.from("feed").select("*").is("action", null);
  if (site) q = q.eq("site", site);
  const { data, error } = await q
    .or(`first_seen_at.gte.${since},price_dropped_at.gte.${since}`)
    .order(col, { ascending: false, nullsFirst: false })
    .limit(200);
  if (error) throw error;
  const rows = (data ?? []).map(normalise);
  return sort === "best" ? rows.sort((a, b) => rank(b) - rank(a)) : rows;
}

/** "Best deals" order: the score, less 2 points a day since it was found (or last cut in price), because
 * older listings are likelier to be gone. The tag still shows the real score. */
export function rank(it: FeedItem, now = Date.now()): number {
  const fresh = Math.max(Date.parse(it.first_seen_at), it.price_dropped_at ? Date.parse(it.price_dropped_at) : 0);
  return it.deal_score - (2 * Math.max(0, now - fresh)) / 86400_000;
}

export async function fetchHistory(action: "saved" | "bought"): Promise<FeedItem[]> {
  const { data, error } = await supabase
    .from("feed")
    .select("*")
    .eq("action", action)
    .order("action_at", { ascending: false })
    .limit(300);
  if (error) throw error;
  return (data ?? []).map(normalise);
}

export async function fetchListing(id: string): Promise<FeedItem | null> {
  const { data, error } = await supabase.from("feed").select("*").eq("id", id).maybeSingle();
  if (error) throw error;
  return data ? normalise(data) : null;
}

export async function setAction(listingId: string, userId: string, action: ActionKind, extra: { paid?: number | null } = {}) {
  const { error } = await supabase
    .from("actions")
    .upsert(
      { listing_id: listingId, user_id: userId, action, created_at: new Date().toISOString(), ...extra },
      { onConflict: "listing_id,user_id" },
    );
  if (error) throw error;
}

/** Bought items: what was paid, and what it sold for (null = not sold yet). */
export async function updateFlip(listingId: string, userId: string, patch: { paid?: number | null; sold_price?: number | null }) {
  const body: Record<string, unknown> = { ...patch };
  if ("sold_price" in patch) body.sold_at = patch.sold_price == null ? null : new Date().toISOString();
  const { error } = await supabase.from("actions").update(body).eq("listing_id", listingId).eq("user_id", userId);
  if (error) throw error;
}

export async function fetchSearchStats(): Promise<Record<string, SearchStats>> {
  const { data, error } = await supabase.from("search_stats").select("*");
  if (error) throw error;
  const out: Record<string, SearchStats> = {};
  for (const r of data ?? [])
    out[r.search_id] = { ...r, deals_7d: Number(r.deals_7d), comp_median: num(r.comp_median), comp_sample: num(r.comp_sample), comp_factor: num(r.comp_factor) };
  return out;
}

export async function clearAction(listingId: string, userId: string) {
  const { error } = await supabase.from("actions").delete().eq("listing_id", listingId).eq("user_id", userId);
  if (error) throw error;
}

export async function fetchSearches(): Promise<SavedSearch[]> {
  const { data, error } = await supabase.from("searches").select("*").order("created_at");
  if (error) throw error;
  return (data ?? []).map((s) => ({ ...s, max_price: Number(s.max_price), min_profit: Number(s.min_profit) }));
}

export async function saveSearch(s: Partial<SavedSearch> & { user_id: string }) {
  const { id, created_at, last_scan, ...rest } = s;
  void created_at;
  void last_scan; // the job's, not ours to write
  const q = id ? supabase.from("searches").update(rest).eq("id", id) : supabase.from("searches").insert(rest);
  const { error } = await q;
  if (error) throw error;
}

export async function deleteSearch(id: string) {
  const { error } = await supabase.from("searches").delete().eq("id", id);
  if (error) throw error;
}

export async function fetchSettings(): Promise<Settings | null> {
  const { data, error } = await supabase.from("settings").select("*").maybeSingle();
  if (error) throw error;
  return data ? { ...data, fee_pct: Number(data.fee_pct) } : null;
}

export async function saveSettings(userId: string, patch: Partial<Settings>) {
  const { error } = await supabase
    .from("settings")
    .update({ ...patch, updated_at: new Date().toISOString() })
    .eq("user_id", userId);
  if (error) throw error;
}

export async function fetchLastRun(): Promise<JobRun | null> {
  const { data, error } = await supabase
    .from("job_runs")
    .select("*")
    .not("finished_at", "is", null)
    .order("id", { ascending: false })
    .limit(1)
    .maybeSingle();
  if (error) throw error;
  return data;
}

/** Deal scores from the past week, to show what an alert threshold would have meant. */
export async function fetchRecentScores(): Promise<{ deal_score: number; signals: string[] }[]> {
  const since = new Date(Date.now() - 7 * 86400_000).toISOString();
  const { data, error } = await supabase.from("feed").select("deal_score, signals").gte("first_seen_at", since).limit(1000);
  if (error) throw error;
  return (data ?? []) as { deal_score: number; signals: string[] }[];
}
