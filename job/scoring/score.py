"""Profit maths and the 0-100 deal score."""
from __future__ import annotations

from job import config
from job.models import Listing, Score, Search
from job.scoring import signals


def shipping_estimate(category: str, estimates: dict | None = None) -> float:
    table = {**config.SHIPPING_DEFAULTS, **(estimates or {})}
    return float(table.get(category, config.SHIPPING_DEFAULTS["tops"]))


def buy_shipping_estimate(listing: Listing, category: str, estimates: dict | None = None) -> float:
    """Shipping to the buyer when the listing doesn't say: UK postage for eBay UK, else the category estimate."""
    if listing.site == "ebay_uk":
        table = config.UK_SHIPPING_GBP
        return round(table.get(category, table["tops"]) * listing.fx_rate, 2)
    return shipping_estimate(category, estimates)


def profit(comp: float, price: float, buy_ship: float, sell_ship: float, fee_pct: float) -> float:
    return round(comp - price - buy_ship - sell_ship - comp * fee_pct / 100.0, 2)


def discount_component(discount_pct: float | None) -> float:
    if discount_pct is None or discount_pct <= 0:
        return 0.0
    return min(100.0, discount_pct / config.DISCOUNT_FULL_MARKS_PCT * 100.0)


def profit_component(est_profit: float | None) -> float:
    if est_profit is None or est_profit <= 0:
        return 0.0
    return min(100.0, est_profit / config.PROFIT_FULL_MARKS_USD * 100.0)


def combine(discount_pct: float | None, signal_score: int, ai_score: int | None, est_profit: float | None = None) -> int:
    base = (config.W_DISCOUNT * discount_component(discount_pct) + config.W_PROFIT * profit_component(est_profit)
            + config.W_SIGNAL * signal_score)
    if ai_score is None:
        total = base / (config.W_DISCOUNT + config.W_PROFIT + config.W_SIGNAL)
    else:
        total = base + config.W_AI * ai_score
    return int(round(max(0.0, min(100.0, total))))


def rescore(discount_pct: float | None, sigs: list[str], ai_score: int | None, est_profit: float | None) -> tuple[int, int]:
    """(signal score, deal score) for a stored row under the current weights, photo-check caps included."""
    sig = min(100, sum(config.SIGNAL_POINTS.get(s, 0) for s in sigs))
    deal = combine(discount_pct, sig, ai_score, est_profit)
    if "ai_suspect" in sigs:
        deal = min(deal, config.AI_FAKE_CAP)
    elif "ai_flaws" in sigs:
        deal = min(deal, config.AI_FLAW_CAP)
    return sig, deal


def score_listing(listing: Listing, search: Search, comp: float | None, settings: dict,
                  low: float | None = None, high: float | None = None, factor: float | None = None) -> Score:
    fee = float(settings.get("fee_pct") or config.DEFAULT_FEE_PCT)
    est = settings.get("shipping_estimates") or {}
    ship_est = shipping_estimate(search.category, est)
    buy_ship = listing.shipping_cost if listing.shipping_cost is not None else buy_shipping_estimate(listing, search.category, est)
    sell_ship = 0.0 if str(settings.get("resale_platform") or "ebay") in config.BUYER_PAYS_SHIPPING else ship_est
    sig_score, sig_hits = signals.compute(listing, search.brand)
    if comp is None:
        return Score(None, None, None, None, sig_score, sig_hits, combine(None, sig_score, None))
    est_profit = profit(comp, listing.price, buy_ship, sell_ship, fee)
    cost = listing.price + buy_ship
    discount = round((comp - cost) / comp * 100.0, 2) if comp > 0 else None
    sc = Score(
        comp_price=comp, est_resale=comp, est_profit=est_profit, discount_pct=discount,
        signal_score=sig_score, signals=sig_hits, deal_score=combine(discount, sig_score, None, est_profit),
        comp_factor=factor or config.COMP_ACTIVE_TO_SOLD,
    )
    set_range(sc, listing, low, high, buy_ship, sell_ship, fee)
    return sc


def set_range(sc: Score, listing: Listing, low: float | None, high: float | None,
              buy_ship: float, sell_ship: float, fee: float) -> None:
    """Where most comps sit (low to high), and the profit at the low end. Losing money there marks the deal
    'wide_range': too uncertain to alert on."""
    sc.comp_low, sc.comp_high = low, high
    sc.profit_low = profit(low, listing.price, buy_ship, sell_ship, fee) if low is not None else None
    sc.signals = [s for s in sc.signals if s != "wide_range"]
    if sc.profit_low is not None and sc.profit_low < config.ALERT_NEEDS_LOW_END_PROFIT:
        sc.signals.append("wide_range")


UNPROVEN = ("ai_unchecked", "ai_unsure")
NO_ALERT_SIGNALS = ("ai_suspect", "ai_flaws", "wide_range", *UNPROVEN)


def alertable(sc: Score, wanted: bool = False) -> bool:
    """Not vetoed by the photo check and still makes money at the low end of the comps. A designer piece must also
    have passed the photo check, unless the user already saved it (`wanted`)."""
    blocks = set(NO_ALERT_SIGNALS) - (set(UNPROVEN) if wanted else set())
    return not (blocks & set(sc.signals))


def fake_prone(brand: str, category: str) -> bool:
    import unicodedata
    plain = unicodedata.normalize("NFKD", brand or "").encode("ascii", "ignore").decode().lower()
    return category in config.FAKE_PRONE_CATEGORIES and any(b in plain for b in config.FAKE_PRONE_BRANDS)


def mark_unproven(sc: Score, brand: str, category: str) -> None:
    """Flag a designer piece the photo check hasn't seen, or couldn't call genuine. It stays in the feed at its
    normal score but doesn't alert."""
    sc.signals = [s for s in sc.signals if s not in UNPROVEN]
    if not fake_prone(brand, category):
        return
    if not sc.ai:
        sc.signals.append("ai_unchecked")
    elif float(sc.ai.get("authenticity_confidence") or 0) < config.AI_GENUINE_CONFIDENCE and "ai_suspect" not in sc.signals:
        sc.signals.append("ai_unsure")


def ai_score_from(result: dict) -> int:
    conf = float(result.get("authenticity_confidence") or 0)
    flags = result.get("red_flags") or []
    cond = str(result.get("condition") or "").lower()
    s = conf * 100 - 8 * len(flags)
    if any(w in cond for w in ("poor", "damaged", "stain", "hole")):
        s -= 15
    return int(max(0, min(100, round(s))))


def ai_flawed(result: dict) -> bool:
    flags = [str(f).lower() for f in (result.get("red_flags") or [])]
    text = " ".join(flags + [str(result.get("condition") or "").lower()])
    return len(flags) >= 3 or any(w in text for w in config.AI_FLAW_WORDS)


def apply_ai(score: Score, result: dict) -> None:
    """Fold an AI verdict into a score. The AI can't make a deal, but it can veto one:
    a likely fake or a damaged item never reaches an alert, whatever the discount."""
    score.ai = result
    score.ai_score = ai_score_from(result)
    score.ai_reason = result.get("one_line_reason")
    score.deal_score = combine(score.discount_pct, score.signal_score, score.ai_score, score.est_profit)
    conf = result.get("authenticity_confidence")
    if conf is not None and float(conf) < config.AI_FAKE_CONFIDENCE:
        score.deal_score = min(score.deal_score, config.AI_FAKE_CAP)
        score.signals = [*score.signals, "ai_suspect"]
    elif ai_flawed(result):
        score.deal_score = min(score.deal_score, config.AI_FLAW_CAP)
        score.signals = [*score.signals, "ai_flaws"]


def ai_says_kids(result: dict) -> bool:
    """The photo check named it a children's piece: not a flip at adult comps, so it's dropped."""
    import re
    text = " ".join(str(result.get(k) or "") for k in ("exact_model", "one_line_reason", "condition")).lower()
    return bool(re.search(config.AI_KIDS_WORDS, text))


def ai_says_wrong_item(result: dict) -> bool:
    """The photo check says this isn't the kind of item searched for (a hood sold alone, a belt in a jacket
    search): its comps don't apply, so it's dropped."""
    return result.get("matches_search") is False


def ai_allowance(budget_left: int, hours_left_today: int) -> int:
    """AI checks for this run. Keep enough for the baseline in every remaining hour; anything
    banked during quiet hours can be spent when a run has more candidates."""
    reserve = config.AI_PER_RUN_MAX * max(0, hours_left_today - 1)
    spare = max(0, budget_left - reserve)
    return max(0, min(budget_left, config.AI_PER_RUN_CEILING, max(config.AI_PER_RUN_MAX, spare)))
