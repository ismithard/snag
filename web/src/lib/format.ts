import type { Category, FeedItem, Site } from "./types";

export const SITE_NAME: Record<Site, string> = { ebay: "eBay", ebay_uk: "eBay UK", poshmark: "Poshmark", depop: "Depop" };
export const CATEGORY_NAME: Record<Category, string> = {
  accessories: "Accessories & belts",
  tops: "Tops",
  bottoms: "Bottoms",
  outerwear: "Outerwear",
  shoes: "Shoes",
  other: "Other (not clothing)",
};

export function money(n: number | null | undefined, opts: { sign?: boolean; cents?: boolean } = {}): string {
  if (n === null || n === undefined || Number.isNaN(n)) return "–";
  const abs = Math.abs(n);
  const s = abs.toLocaleString("en-US", {
    minimumFractionDigits: opts.cents ? 2 : 0,
    maximumFractionDigits: opts.cents ? 2 : 0,
  });
  const sign = n < 0 ? "−" : opts.sign ? "+" : "";
  return sign + "$" + s;
}

/** What the seller asks, in the currency they ask it in: "£45" on eBay UK, "$57" elsewhere. */
export function askPrice(item: Pick<FeedItem, "price" | "orig_price">, opts: { cents?: boolean } = {}): string {
  return item.orig_price == null ? money(item.price, opts) : money(item.orig_price, opts).replace("$", "£");
}

export function ago(iso: string | null | undefined, now = Date.now()): string {
  if (!iso) return "";
  const mins = Math.max(0, Math.round((now - new Date(iso).getTime()) / 60000));
  if (mins < 1) return "just now";
  if (mins < 60) return mins + " min ago";
  const h = Math.round(mins / 60);
  if (h < 24) return h + " h ago";
  const d = Math.round(h / 24);
  return d === 1 ? "yesterday" : d + " days ago";
}

/** Compact age for dense rows: "now", "12m", "3h", "2d". */
export function shortAgo(iso: string | null | undefined, now = Date.now()): string {
  if (!iso) return "";
  const mins = Math.max(0, Math.round((now - new Date(iso).getTime()) / 60000));
  if (mins < 1) return "now";
  if (mins < 60) return mins + "m";
  const h = Math.round(mins / 60);
  return h < 24 ? h + "h" : Math.round(h / 24) + "d";
}

const SIGNAL_TEXT: Record<string, string> = {
  misspelled_brand: "Brand is misspelled, so fewer buyers will find it",
  brand_only_in_description: "Brand isn't in the title, only the description",
  few_photos: "Only a few photos",
  new_or_low_rated_seller: "New or low-rated seller",
  open_to_offers: "Seller is open to offers",
  best_offer: "Best Offer is on (most eBay listings: no points, but worth an offer)",
  stale_listing: "Listed over 30 days ago",
  size_unverified: "Size isn't stated, check before buying",
  ai_suspect: "The photo check thinks this may not be genuine",
  ai_flaws: "The photo check spotted damage or wear",
  ai_unchecked: "The photo check hasn't looked at this yet. Designer pieces are often copied, so check it's genuine. It won't alert you",
  ai_unsure: "The photo check couldn't tell if this is genuine, so it won't alert you",
  wide_range: "Prices for this vary a lot. At the low end it wouldn't make money, so it won't alert you",
};

const SIGNAL_SHORT: Record<string, string> = {
  misspelled_brand: "misspelled brand",
  brand_only_in_description: "brand not in title",
  few_photos: "few photos",
  new_or_low_rated_seller: "new seller",
  open_to_offers: "takes offers",
  stale_listing: "listed 30+ days",
  size_unverified: "size not stated",
  ai_flaws: "flaws spotted",
  ai_unchecked: "photo not checked",
};

export const signalText = (s: string) => SIGNAL_TEXT[s] ?? s;

export function shortReason(item: FeedItem): string {
  if (item.signals.includes("ai_suspect")) return "Possible fake. " + (item.ai_reason ?? "");
  if (item.prev_price !== null && item.prev_price > item.price)
    return "Price cut from " + money(item.prev_price) + ". " + (item.ai_reason ?? "");
  if (item.ai_reason) return item.ai_reason;
  const parts: string[] = [];
  if (item.discount_pct !== null && item.discount_pct > 0) parts.push(Math.round(item.discount_pct) + "% under comps");
  for (const s of item.signals) if (SIGNAL_SHORT[s]) parts.push(SIGNAL_SHORT[s]);
  const text = parts.slice(0, 3).join(", ");
  return text ? text[0].toUpperCase() + text.slice(1) : "";
}

/** Smaller photo for 88px rows: eBay and Poshmark both encode the size in the URL. */
export function thumb(url: string | undefined): string | undefined {
  if (!url) return url;
  if (url.includes("ebayimg.com")) return url.replace(/s-l\d+\./, "s-l300.");
  if (url.includes("cloudfront.net/posts/")) return url.replace(/\/(l_|m_)(wp_)?/, "/s_$2");
  return url;
}

// Same clean-up the job uses to price a listing against its own title (job/scoring/comps.py item_query).
const NOISE = new Set(
  `size sz mens men's men womens women's women ladies unisex nwt nwot euc guc vguc new with tags tag without the and
for a an in of on excellent condition great good gently used pre owned preowned rare authentic genuine free
shipping ship fast bundle look see photos pics read description nice cute xs s m l xl xxl xxxl 2xl 3xl 4xl
small medium large xlarge x-large xx-large petite tall regular fit men’s women’s`.split(/\s+/),
);
const SIZEISH = /^(?:\d{1,2}(?:x\d{1,2})?|w\d{2}|l\d{2}|\d{2}[wl]|(?:us|uk|eu)\d+|\d{1,2}\.\d|\d?x?l?t)$/;

/** "Carhartt J97 Duck Detroit Jacket Mens XL EUC" -> "carhartt j97 duck detroit jacket". */
export function soldQuery(title: string, brand?: string | null, maxWords = 7): string {
  const b = (brand ?? "").toLowerCase().trim();
  const t = title.toLowerCase();
  const words: string[] = b && !t.includes(b) ? b.split(/\s+/) : [];
  for (let w of title.toLowerCase().replace(/[^\p{L}\p{N}\s'&-]/gu, " ").split(/\s+/)) {
    w = w.replace(/^[-'&]+|[-'&]+$/g, "");
    if (!w || w.length < 2 || NOISE.has(w) || SIZEISH.test(w) || words.includes(w)) continue;
    words.push(w);
    if (words.length >= maxWords) break;
  }
  return words.join(" ");
}

// A US "jumper" is a pinafore dress: UK titles go into US words for US searches and relisting (job/config.py UK_TO_US_WORDS).
const UK_TO_US: Record<string, string> = { jumper: "sweater", jumpers: "sweaters", trousers: "pants", waistcoat: "vest", bodywarmer: "vest" };

export function usTitle(item: Pick<FeedItem, "title" | "site">): string {
  if (item.site !== "ebay_uk") return item.title;
  return item.title.replace(/[A-Za-z]+/g, (w) => {
    const us = UK_TO_US[w.toLowerCase()];
    return !us ? w : w === w.toUpperCase() ? us.toUpperCase() : w[0] === w[0].toUpperCase() ? us[0].toUpperCase() + us.slice(1) : us;
  });
}

/** Where a reseller checks what an item has actually sold for. Opened by hand, never fetched by the app. */
export function soldLinks(title: string, brand?: string | null): { site: string; url: string }[] {
  const q = encodeURIComponent(soldQuery(title, brand));
  return [
    { site: "eBay", url: `https://www.ebay.com/sch/i.html?_nkw=${q}&LH_Sold=1&LH_Complete=1` },
    { site: "Poshmark", url: `https://poshmark.com/search?query=${q}&availability=sold_out` },
  ];
}

const SIZE_WORDS: Record<string, string> = {
  "extra small": "XS", "x-small": "XS", xsmall: "XS", small: "S", medium: "M", large: "L",
  "extra large": "XL", "x-large": "XL", xlarge: "XL", "xx-large": "XXL", xxlarge: "XXL", "xxx-large": "3XL",
};

/** "Medium" -> "M", "X-Large Tall" -> "XL Tall": short enough for a dense row. */
export function compactSize(size: string | null | undefined): string | null {
  if (!size) return null;
  let s = size.trim();
  for (const [word, short] of Object.entries(SIZE_WORDS).sort((a, b) => b[0].length - a[0].length)) {
    const re = new RegExp("\\b" + word.replace("-", "-?") + "\\b", "i");
    if (re.test(s)) {
      s = s.replace(re, short);
      break;
    }
  }
  return s.length <= 9 ? s : null;
}

/** A clean title for relisting a flip: brand up front, the AI's model words added, size at the end, no
 * "L@@K!!" filler, within eBay's 80 characters. Fixing a bad title is often the whole flip. */
export function relistTitle(item: Pick<FeedItem, "title" | "size" | "search_brand" | "ai">): string {
  let t = item.title
    .replace(/\b(l@@k|look!+|wow+|must see|must have|fast ship(ping)?)\b/gi, " ")
    .replace(/[!*~#]+/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  const lower = () => t.toLowerCase();
  const brand = item.search_brand?.trim();
  if (brand && !lower().includes(brand.toLowerCase())) t = brand + " " + t;
  const model = item.ai?.exact_model?.trim();
  if (model && model.length <= 40) {
    const extra = model.split(/\s+/).filter((w) => !lower().split(/\s+/).includes(w.toLowerCase()) && (!brand || !brand.toLowerCase().includes(w.toLowerCase())));
    if (extra.length) t += " " + extra.join(" ");
  }
  const size = item.size?.trim();
  if (size && !new RegExp("(^|\\s)(size\\s*)?" + size.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "(\\s|$)", "i").test(t)) t += " Size " + size;
  if (t.length > 80) t = t.slice(0, 81).replace(/\s+\S*$/, "");
  return t;
}
