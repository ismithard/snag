import { describe, expect, it } from "vitest";
import { costs, expectedProfit, soldProfit, suggestedOffer, withLiveProfit } from "../flip";
import { askPrice, compactSize, money, relistTitle, shortAgo, shortReason, soldLinks, soldQuery, thumb, usTitle } from "../format";
import { rank } from "../api";
import type { FeedItem, Settings } from "../types";

const item = (over: Partial<FeedItem> = {}): FeedItem => ({
  id: "1", site: "poshmark", search_id: "s", title: "Carhartt Detroit jacket", price: 20, shipping_cost: 8.27,
  url: "u", image_urls: [], size: "M", seller_rating: null, seller_sales_count: null, listed_at: null,
  first_seen_at: new Date().toISOString(), comp_price: 74, est_profit: 24.44, discount_pct: 62, signal_score: 0,
  signals: [], ai_score: null, ai_reason: null, deal_score: 78, search_label: "Carhartt", action: null, action_at: null,
  ai: null, comp_sample: 48, comp_source: "poshmark", paid: null, sold_price: null, sold_at: null, description: null,
  category: "outerwear", comp_basis: "search", prev_price: null, price_dropped_at: null, ...over,
});
const settings = { fee_pct: 13, shipping_estimates: { accessories: 5, tops: 8, bottoms: 9, outerwear: 12, shoes: 15 } } as Settings;

describe("flip maths", () => {
  it("uses the listing's shipping and the category's sell-side estimate", () => {
    expect(costs(item(), settings)).toMatchObject({ fee: 13, sellShip: 12, buyShip: 8.27, buyShipEstimated: false });
    expect(costs(item({ shipping_cost: null }), settings).buyShip).toBe(12);
  });
  it("non-clothing searches have their own shipping estimate, even before the user's settings know it", () => {
    expect(costs(item({ category: "other", shipping_cost: null }), settings)).toMatchObject({ buyShip: 6, sellShip: 6 });
  });
  it("real profit = sold − fees − shipping out − paid", () => {
    expect(soldProfit(item({ paid: 26, sold_price: 70 }), settings)).toBe(22.9);
    expect(soldProfit(item(), settings)).toBeNull();
  });
  it("defaults paid to price + shipping in", () => {
    expect(soldProfit(item({ sold_price: 70 }), settings)).toBe(20.63);
  });
  it("adjusts the expected profit by what was actually paid", () => {
    expect(expectedProfit(item({ paid: 26 }), settings)).toBe(26.71);
    expect(expectedProfit(item(), settings)).toBe(24.44);
  });
  it("suggests ~20% off on Poshmark, and on eBay only when the seller takes offers", () => {
    expect(suggestedOffer(item())).toEqual({ offer: 16, profit: 28.44 });
    expect(suggestedOffer(item({ site: "ebay" }))).toBeNull();
    expect(suggestedOffer(item({ site: "ebay", signals: ["open_to_offers"] }))?.offer).toBe(16);
    expect(suggestedOffer(item({ site: "ebay", signals: ["best_offer"] }))?.offer).toBe(16); // eBay Best Offer switch
    expect(suggestedOffer(item({ price: 8 }))).toBeNull();
  });
});

describe("eBay UK", () => {
  const uk = (over: Partial<FeedItem> = {}) => item({ site: "ebay_uk", price: 63.5, orig_price: 50, orig_currency: "GBP", shipping_cost: 3.81, comp_price: 200, ...over });
  it("shows the pounds the seller asks, and works the profit out in dollars", () => {
    expect(askPrice(uk())).toBe("£50");
    expect(askPrice(item())).toBe("$20");
    // 200 - 63.50 - 3.81 - 12 out (US) - 13%: the same sum as job/tests/test_ebay_uk.py
    expect(withLiveProfit(uk(), settings).est_profit).toBe(94.69);
  });
  it("estimates UK postage in pounds when the listing doesn't say", () => {
    expect(costs(uk({ shipping_cost: null }), settings)).toMatchObject({ buyShip: 8.89, sellShip: 12, buyShipEstimated: true });
  });
  it("puts UK words into US ones for sold searches and relisting", () => {
    expect(usTitle(uk({ title: "Jaeger Wool Jumper" }))).toBe("Jaeger Wool Sweater");
    expect(usTitle(item({ title: "Jaeger Wool Jumper" }))).toBe("Jaeger Wool Jumper");
  });
  it("suggests a round offer in pounds", () => {
    expect(suggestedOffer(uk({ signals: ["best_offer"], est_profit: 94.69 }))).toEqual({ offer: 50.8, gbp: 40, profit: 107.39 });
  });
});

describe("formatting", () => {
  it("money", () => {
    expect(money(24.44, { sign: true })).toBe("+$24");
    expect(money(-3.5, { cents: true })).toBe("−$3.50");
    expect(money(null)).toBe("–");
  });
  it("short ages", () => {
    const now = Date.parse("2026-12-17T12:00:00Z");
    expect(shortAgo("2026-12-17T11:48:00Z", now)).toBe("12m");
    expect(shortAgo("2026-12-17T09:00:00Z", now)).toBe("3h");
  });
  it("flags possible fakes first in the one-line reason", () => {
    expect(shortReason(item({ signals: ["ai_suspect"], ai_reason: "Logo looks off" }))).toBe("Possible fake. Logo looks off");
    expect(shortReason(item({ signals: ["few_photos"] }))).toBe("62% under comps, few photos");
  });
  it("asks for small photos for rows", () => {
    expect(thumb("https://i.ebayimg.com/images/g/x/s-l1600.jpg")).toContain("s-l300.");
  });
});

describe("price cuts", () => {
  it("lead the one-line reason", () => {
    expect(shortReason(item({ prev_price: 30, ai_reason: "Clean jacket" }))).toBe("Price cut from $30. Clean jacket");
    expect(shortReason(item({ prev_price: 18, signals: ["few_photos"] }))).toBe("62% under comps, few photos");
  });
});

describe("best-deals order", () => {
  it("lets a fresher deal pass an older one a few points better", () => {
    const now = Date.parse("2026-12-17T12:00:00Z");
    const old = item({ deal_score: 80, first_seen_at: "2026-12-12T12:00:00Z" });
    const fresh = item({ deal_score: 75, first_seen_at: "2026-12-17T10:00:00Z" });
    const cut = item({ deal_score: 75, first_seen_at: "2026-12-10T12:00:00Z", price_dropped_at: "2026-12-17T11:00:00Z" });
    expect(rank(fresh, now)).toBeGreaterThan(rank(old, now));
    expect(rank(cut, now)).toBeGreaterThan(rank(old, now));
  });
});

describe("sold-price links", () => {
  it("keeps brand and model words, drops sizes and condition talk", () => {
    expect(soldQuery("Carhartt J97 Duck Detroit Jacket Mens XL EUC")).toBe("carhartt j97 duck detroit jacket");
    expect(soldQuery("Vintage Levi's 501 Jeans W32 L30 USA")).toBe("vintage levi's 501 jeans usa");
    expect(soldQuery("Polo Ralph Lauren Bear Sweater Size L NWT!!")).toBe("polo ralph lauren bear sweater");
  });
  it("adds the search's brand when the title leaves it out", () => {
    expect(soldQuery("Plaid jacket", "Burberry")).toBe("burberry plaid jacket");
    expect(soldQuery("Burberry Nova check scarf", "Burberry")).toBe("burberry nova check scarf");
  });
  it("builds sold-filtered searches", () => {
    const [ebay, posh] = soldLinks("Patagonia Retro-X Fleece M");
    expect(ebay.url).toBe("https://www.ebay.com/sch/i.html?_nkw=patagonia%20retro-x%20fleece&LH_Sold=1&LH_Complete=1");
    expect(posh.url).toContain("availability=sold_out");
  });
});

describe("compactSize", () => {
  it("shortens size words for rows", () => {
    expect(compactSize("Medium")).toBe("M");
    expect(compactSize("X-Large Tall")).toBe("XL Tall");
    expect(compactSize("XLarge")).toBe("XL");
    expect(compactSize("Extra Small")).toBe("XS");
    expect(compactSize("32x30")).toBe("32x30");
    expect(compactSize("One size fits most and more")).toBeNull();
    expect(compactSize(null)).toBeNull();
  });
});

describe("relistTitle", () => {
  it("puts the brand first, adds model words and size, drops filler", () => {
    expect(relistTitle({ title: "Plaid jacket XLT", size: "XLT", search_brand: "Carhartt", ai: { exact_model: "Sherpa Lined Shirt Jac" } }))
      .toBe("Carhartt Plaid jacket XLT Sherpa Lined Shirt Jac");
    expect(relistTitle({ title: "L@@K!! Carhartt duck jacket", size: "M", search_brand: "Carhartt", ai: { exact_model: "J97 Detroit Jacket" } }))
      .toBe("Carhartt duck jacket J97 Detroit Size M");
  });
  it("stays within eBay's 80 characters", () => {
    const long = relistTitle({ title: "Arc'teryx " + "very long words here ".repeat(6), size: "L", search_brand: "Arc'teryx", ai: null });
    expect(long.length).toBeLessThanOrEqual(80);
  });
});

describe("selling where the buyer pays shipping", () => {
  it("drops the seller's shipping on Poshmark but still estimates shipping in", () => {
    const posh = { ...settings, resale_platform: "poshmark", fee_pct: 20 } as Settings;
    expect(costs(item({ shipping_cost: null }), posh)).toMatchObject({ sellShip: 0, buyShip: 12, buyerPaysShipping: true });
    expect(soldProfit(item({ paid: 26, sold_price: 70 }), posh)).toBe(30);
  });
});

describe("withLiveProfit", () => {
  it("matches the job's maths with the same settings", () => {
    expect(withLiveProfit(item({ comp_price: 74.38 }), settings).est_profit).toBe(24.44);
  });
  it("follows a switch to Poshmark at once", () => {
    const posh = { ...settings, resale_platform: "poshmark", fee_pct: 20 } as Settings;
    expect(withLiveProfit(item({ comp_price: 74.38 }), posh).est_profit).toBe(31.23);
  });
});
