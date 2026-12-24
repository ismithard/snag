export type Site = "ebay" | "ebay_uk" | "poshmark" | "depop";
export type ActionKind = "saved" | "dismissed" | "bought";
export type Category = "accessories" | "tops" | "bottoms" | "outerwear" | "shoes" | "other";

export interface FeedItem {
  id: string;
  site: Site;
  search_id: string;
  title: string;
  price: number;
  shipping_cost: number | null;
  url: string;
  image_urls: string[];
  size: string | null;
  seller_rating: number | null;
  seller_sales_count: number | null;
  listed_at: string | null;
  first_seen_at: string;
  comp_price: number | null;
  est_profit: number | null;
  discount_pct: number | null;
  signal_score: number;
  signals: string[];
  ai_score: number | null;
  ai_reason: string | null;
  deal_score: number;
  search_label: string;
  action: ActionKind | null;
  action_at: string | null;
  ai: AiVerdict | null;
  comp_sample: number | null;
  comp_source: "ebay" | "poshmark" | null;
  paid: number | null;
  sold_price: number | null;
  sold_at: string | null;
  description: string | null;
  category: Category | null;
  comp_basis: "search" | "listing" | "similar" | null;
  /** With comp_basis "similar": the model word it shares with the listings it was priced on. */
  comp_word?: string | null;
  prev_price: number | null;
  price_dropped_at: string | null;
  /** The search's brand, for titles that leave it out. */
  search_brand?: string | null;
  /** Resale at the low and high end of the comps (25th and 75th percentile, in sold terms). */
  comp_low?: number | null;
  comp_high?: number | null;
  /** The active->sold factor used: 0.85 until this search has sold data. */
  comp_factor?: number | null;
  /** eBay UK: what the seller asks, in their own currency. price and shipping_cost are always USD. */
  orig_price?: number | null;
  orig_currency?: string | null;
}

export interface AiVerdict {
  authenticity_confidence?: number;
  condition?: string;
  exact_model?: string;
  red_flags?: string[];
  one_line_reason?: string;
}

export interface SearchStats {
  search_id: string;
  deals_7d: number;
  last_found_at: string | null;
  best_7d: number | null;
  comp_median: number | null;
  comp_sample: number | null;
  comp_source: "ebay" | "poshmark" | null;
  /** This search's active->sold factor (null: the 0.85 default). */
  comp_factor?: number | null;
}

export interface SavedSearch {
  id: string;
  user_id: string;
  label: string;
  brand: string;
  keywords: string;
  exclude_keywords: string;
  size: string;
  category: Category;
  max_price: number;
  min_profit: number;
  active: boolean;
  created_at: string;
  /** Written by the hourly job: what its last scan saw for this search. */
  last_scan?: { at: string; under_max: number; matched: number; new_deals: number } | null;
}

export interface Settings {
  user_id: string;
  resale_platform: string;
  fee_pct: number;
  shipping_estimates: Record<Category, number>;
  alert_threshold: number;
  quiet_hours: { start: string; end: string } | null;
  timezone: string;
  /** Buys in the UK: eBay UK is scanned too, and Deals gets a tab per site. */
  uk_buying?: boolean;
}

export interface SiteRun {
  ok: number;
  failed: number;
  fetched: number;
  error: string | null;
}

export interface JobRun {
  id: number;
  finished_at: string | null;
  runner: string | null;
  summary: {
    sites?: Partial<Record<Site, SiteRun>>;
    candidates?: number;
    saved?: number;
  } | null;
}
