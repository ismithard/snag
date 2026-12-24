import type { FeedItem, Settings } from "./types";

const DEFAULT_SHIP = { accessories: 5, tops: 8, bottoms: 9, outerwear: 12, shoes: 15, other: 6 };
/** UK postage to the buyer when the listing doesn't say, in pounds (job/config.py UK_SHIPPING_GBP). */
const UK_SHIP_GBP = { accessories: 4, tops: 4, bottoms: 5, outerwear: 7, shoes: 6, other: 4 };
export const BUYER_PAYS = ["poshmark", "depop"];

/** The exchange rate the listing was converted at (1 for listings in dollars). */
export function usdPerUnit(item: Pick<FeedItem, "price" | "orig_price">): number {
  return item.orig_price ? item.price / item.orig_price : 1;
}

/** The numbers behind a deal, from the user's own settings. */
export function costs(item: FeedItem, settings: Settings | null) {
  const fee = settings?.fee_pct ?? 13;
  const table = { ...DEFAULT_SHIP, ...(settings?.shipping_estimates ?? {}) };
  const shipEstimate = item.category ? table[item.category] ?? 8 : 8;
  // Poshmark and Depop buyers pay for the label, so selling there costs the seller no shipping.
  const buyerPaysShipping = BUYER_PAYS.includes(settings?.resale_platform ?? "ebay");
  const sellShip = buyerPaysShipping ? 0 : shipEstimate;
  const buyEstimate =
    item.site === "ebay_uk" ? round2((item.category ? UK_SHIP_GBP[item.category] ?? 4 : 4) * usdPerUnit(item)) : shipEstimate;
  const buyShip = item.shipping_cost ?? buyEstimate;
  return { fee, sellShip, buyShip, buyShipEstimated: item.shipping_cost === null, buyerPaysShipping };
}

/**
 * Re-derive the estimate from the resale price with the user's *current* settings, so switching to Poshmark
 * (no shipping out, 20% fees) or changing a shipping estimate shows up on every deal at once, and the deal
 * sheet's ledger always adds up to the profit shown.
 */
export function withLiveProfit(item: FeedItem, settings: Settings | null): FeedItem {
  if (item.comp_price == null || !settings) return item;
  const { fee, sellShip, buyShip } = costs(item, settings);
  const est = round2(item.comp_price - item.price - buyShip - sellShip - (item.comp_price * fee) / 100);
  return est === item.est_profit ? item : { ...item, est_profit: est };
}

/** What a sale actually made: sold price less fees, shipping out, and what was paid. */
export function soldProfit(item: FeedItem, settings: Settings | null): number | null {
  if (item.sold_price == null) return null;
  const { fee, sellShip, buyShip } = costs(item, settings);
  const paid = item.paid ?? item.price + buyShip;
  return round2(item.sold_price - item.sold_price * (fee / 100) - sellShip - paid);
}

/** Profit still expected on something bought but not sold, adjusted for what was really paid. */
export function expectedProfit(item: FeedItem, settings: Settings | null): number | null {
  if (item.est_profit == null) return null;
  if (item.paid == null) return item.est_profit;
  const { buyShip } = costs(item, settings);
  return round2(item.est_profit + (item.price + buyShip - item.paid));
}

/**
 * An opening offer worth trying. Poshmark takes offers on every listing; on eBay when Best Offer is
 * on or the seller says so. About 20% off is a common first offer that sellers often counter rather than decline.
 */
export function suggestedOffer(item: FeedItem): { offer: number; profit: number | null; gbp?: number } | null {
  const takesOffers =
    item.site === "poshmark" || item.signals.includes("open_to_offers") || item.signals.includes("best_offer");
  if (!takesOffers || item.price < 10) return null;
  if (item.orig_price != null) {
    // a round number in the seller's own currency
    const gbp = Math.floor(item.orig_price * 0.8);
    const usd = round2(gbp * usdPerUnit(item));
    return { offer: usd, gbp, profit: item.est_profit == null ? null : round2(item.est_profit + (item.price - usd)) };
  }
  const offer = Math.floor(item.price * 0.8);
  if (offer >= item.price) return null;
  return { offer, profit: item.est_profit == null ? null : round2(item.est_profit + (item.price - offer)) };
}

const round2 = (n: number) => Math.round(n * 100) / 100;
