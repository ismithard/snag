from datetime import datetime, timedelta, timezone

import pytest

from job import config, run
from job.models import Listing, Search
from job.run import in_quiet_hours, reason_from_signals
from job.scoring import comps, filters, score, signals

NOW = datetime(2026, 12, 17, 12, tzinfo=timezone.utc)


def L(**kw):
    base = dict(site="ebay", site_listing_id="1", title="Patagonia Synchilla fleece mens M", price=20.0,
                url="u", image_urls=["a", "b", "c", "d", "e"])
    base.update(kw)
    return Listing(**base)


S = Search(id="s", user_id="u", label="p", brand="Patagonia", keywords="fleece", size="M",
           category="outerwear", max_price=45, min_profit=10)


# ---------- comps ----------
def test_iqr_drops_outliers():
    prices = [40, 42, 45, 44, 41, 43, 46, 400, 1]
    kept = comps.trim_outliers(prices)
    assert 400 not in kept and 1 not in kept


def test_median_and_sold_factor():
    med, n = comps.median_active([40, 42, 44, 46, 48, 50])
    assert med == 45 and n == 6
    assert comps.comp_price(med) == pytest.approx(38.25)


def test_too_few_comps():
    assert comps.median_active([10, 20])[0] is None


# ---------- profit / score ----------
def test_profit_formula():
    # comp 100 - price 30 - buy ship 8 - sell ship 12 - 13% fee 13 = 37
    assert score.profit(100, 30, 8, 12, 13) == 37


def test_discount_component_mapping():
    # full marks at 70% off (was 50%), so a 70%-off deal outranks a 50%-off one
    assert score.discount_component(0) == 0
    assert score.discount_component(35) == 50
    assert score.discount_component(50) == pytest.approx(100 * 50 / 70)
    assert score.discount_component(70) == 100
    assert score.discount_component(90) == 100
    assert score.discount_component(-10) == 0


def test_profit_component_mapping():
    assert score.profit_component(None) == 0
    assert score.profit_component(-5) == 0
    assert score.profit_component(37.5) == 50
    assert score.profit_component(75) == 100
    assert score.profit_component(200) == 100


def test_combine_weights_and_renormalises_without_ai():
    # discount 40%, profit 20%, signals 25%, photo check 15%
    assert score.combine(70, 0, None, 75) == round((40 + 20) / 0.85)
    assert score.combine(70, 100, 100, 75) == 100
    assert score.combine(35, 40, 80, 37.5) == round(0.4 * 50 + 0.2 * 50 + 0.25 * 40 + 0.15 * 80)


def test_dollar_profit_separates_equal_discounts():
    """Same 50% off: a $100 profit must outscore a $15 one."""
    assert score.combine(50, 0, None, 100) > score.combine(50, 0, None, 15) + 10


def test_score_listing_uses_estimates_when_shipping_unknown():
    sc = score.score_listing(L(shipping_cost=None), S, 80.0, {"fee_pct": 13})
    # 80 - 20 - 12 (outerwear est, buy) - 12 (sell) - 10.4 fee
    assert sc.est_profit == pytest.approx(25.6)
    assert sc.discount_pct == pytest.approx((80 - 32) / 80 * 100)


def test_score_listing_custom_settings():
    sc = score.score_listing(L(shipping_cost=5), S, 80.0,
                             {"fee_pct": 20, "shipping_estimates": {"outerwear": 10}})
    assert sc.est_profit == pytest.approx(80 - 20 - 5 - 10 - 16)


def test_no_comp_means_no_profit():
    sc = score.score_listing(L(), S, None, {})
    assert sc.est_profit is None


def test_ai_score():
    assert score.ai_score_from({"authenticity_confidence": 0.9, "red_flags": []}) == 90
    assert score.ai_score_from({"authenticity_confidence": 0.9, "red_flags": ["a", "b"], "condition": "stained"}) == 59


# ---------- signals ----------
@pytest.mark.parametrize("title,brand,expected", [
    ("Ralph Loren cable knit sweater", "Ralph Lauren", True),
    ("Polo Ralph Lauren cable knit", "Ralph Lauren", False),
    ("Vintage Carhart Detroit jacket", "Carhartt", True),
    ("Patagucci fleece", "Patagonia", False),  # slang, too far for fuzzy
    ("Arcteryx Beta AR", "Arc'teryx", False),   # same letters, not a misspelling
    ("Stussy tee", "Stüssy", False),
    ("Barbor wax jacket", "Barbour", True),
    ("Nice blue jacket", "Barbour", False),
])
def test_misspelled_brand(title, brand, expected):
    assert signals.misspelled_brand(title, brand) is expected


def test_signals_all():
    l = L(title="Ralph Loren sweater OBO", description="", image_urls=["a"], seller_rating=4.2,
          rating_scale="5star", listed_at=NOW - timedelta(days=45))
    s, hits = signals.compute(l, "Ralph Lauren", now=NOW)
    assert set(hits) == {"misspelled_brand", "few_photos", "new_or_low_rated_seller", "open_to_offers", "stale_listing"}
    assert s == 90


def test_brand_only_in_description_and_cap():
    l = L(title="Vintage fleece pullover", description="Genuine Patagonia, make an offer",
          image_urls=["a"], seller_sales_count=2, listed_at=NOW - timedelta(days=90))
    s, hits = signals.compute(l, "Patagonia", now=NOW)
    assert "brand_only_in_description" in hits and "open_to_offers" in hits
    assert s == 85


def test_ebay_pct_rating():
    _, hits = signals.compute(L(seller_rating=99.5, rating_scale="pct", seller_sales_count=500), "Patagonia", now=NOW)
    assert "new_or_low_rated_seller" not in hits
    _, hits = signals.compute(L(seller_rating=95.0, rating_scale="pct", seller_sales_count=500), "Patagonia", now=NOW)
    assert "new_or_low_rated_seller" in hits


# ---------- filters ----------
@pytest.mark.parametrize("title,size_field,ok,verified", [
    ("Patagonia fleece mens M", None, True, True),
    ("Patagonia fleece size medium", None, True, True),
    ("Patagonia fleece size L", None, False, True),
    ("Patagonia fleece XL", None, False, True),
    ("Patagonia fleece", None, True, False),
    ("Patagonia fleece", "M", True, True),
    ("Patagonia fleece", "L", False, True),
])
def test_size(title, size_field, ok, verified):
    assert filters.size_matches(S, L(title=title, size=size_field)) == (ok, verified)


def test_numeric_size():
    s = Search(id="s", user_id="u", label="l", brand="Levi's", size="32", max_price=30)
    assert filters.size_matches(s, L(title="Levis 501 32x30"))[0] is True
    assert filters.size_matches(s, L(title="Levis 501 34x32")) == (False, True)
    assert filters.size_matches(s, L(title="Levis 501", size="32x30")) == (True, True)


def test_excludes_and_price():
    s = Search(id="s", user_id="u", label="l", brand="Carhartt", exclude_keywords="kids, toddler", max_price=60)
    assert filters.passes_prefilter(s, L(title="Carhartt kids jacket"))[0] is False
    assert filters.passes_prefilter(s, L(title="Carhartt replica jacket"))[0] is False
    assert filters.passes_prefilter(s, L(title="Carhartt jacket", price=70))[0] is False
    assert filters.passes_prefilter(s, L(title="Carhartt jacket", price=40))[0] is True


# ---------- run helpers ----------
def test_quiet_hours_overnight():
    st = {"quiet_hours": {"start": "22:00", "end": "07:00"}, "timezone": "UTC"}
    assert in_quiet_hours(st, datetime(2026, 12, 17, 23, tzinfo=timezone.utc))
    assert in_quiet_hours(st, datetime(2026, 12, 17, 3, tzinfo=timezone.utc))
    assert not in_quiet_hours(st, datetime(2026, 12, 17, 12, tzinfo=timezone.utc))
    assert not in_quiet_hours({}, NOW)


def test_reason_from_signals():
    sc = score.score_listing(L(title="Patagona fleece M OBO"), S, 80.0, {})
    r = reason_from_signals(sc)
    assert "under comps" in r and "misspelled brand" in r


# ---------- AI veto, bundles, AI budget ----------
from job.models import Score  # noqa: E402


def _good_score():
    return Score(comp_price=200, est_resale=200, est_profit=80, discount_pct=70, signal_score=20,
                 signals=[], deal_score=score.combine(70, 20, None, 80))


def test_ai_fake_caps_score_below_alert():
    sc = _good_score()
    score.apply_ai(sc, {"authenticity_confidence": 0.1, "red_flags": ["AI generated image"], "condition": "?",
                        "one_line_reason": "Looks like a scam"})
    assert sc.deal_score <= 25 and "ai_suspect" in sc.signals and sc.ai_reason == "Looks like a scam"


def test_ai_flaws_keep_it_out_of_alerts():
    sc = _good_score()
    score.apply_ai(sc, {"authenticity_confidence": 0.95, "red_flags": ["Pockets separated from coat"],
                        "condition": "Good with flaws"})
    assert sc.deal_score <= 60 and "ai_flaws" in sc.signals


def test_ai_clean_verdict_keeps_high_score():
    sc = _good_score()
    score.apply_ai(sc, {"authenticity_confidence": 0.95, "red_flags": [], "condition": "Excellent used condition"})
    assert sc.deal_score >= 70 and not {"ai_suspect", "ai_flaws"} & set(sc.signals)


@pytest.mark.parametrize("title,hit", [
    ("3 Hoodies XL See Photos", True),
    ("Set of 2 Polo shirts", True),
    ("Two jackets Carhartt", True),
    ("Carhartt J97 jacket size 2XL", False),
    ("Levi's 501 32x30", False),
    ("Patagonia Synchilla 1/4 zip", False),
    ("3 Jumpers size M Pringle", True),                 # UK word for sweaters
    ("Jaeger lambswool jumper M", False),
])
def test_bundles_excluded(title, hit):
    s = Search(id="s", user_id="u", label="x", brand="Carhartt", keywords="", max_price=100)
    assert (filters.excluded(s, L(title=title)) is not None) == hit


def test_ai_allowance_banks_quiet_hours():
    assert score.ai_allowance(50, 24) == 4          # 46 kept for the other 23 runs
    assert score.ai_allowance(46, 23) == 2          # steady state: baseline
    assert score.ai_allowance(40, 6) == 6           # banked budget late in the day, capped by ceiling
    assert score.ai_allowance(1, 3) == 1            # never more than what's left
    assert score.ai_allowance(0, 10) == 0


def test_digest_push(monkeypatch):
    import job.run as run
    sent, marked = [], []

    class FakeDB:
        def delete_subscription(self, _id): pass
        def mark_alerted(self, ids): marked.extend(ids)

    monkeypatch.setattr(run.push, "send", lambda sub, payload: sent.append(payload) or "ok")
    held = [{"id": "a", "title": "Carhartt Detroit jacket", "price": "20", "est_profit": "31.5", "site": "poshmark", "image_urls": ["i"]},
            {"id": "b", "title": "Patagonia fleece", "price": "15", "est_profit": "12", "site": "ebay", "image_urls": []}]
    assert run.send_digest(FakeDB(), [{"id": 1}], held) == 1
    assert sent[0]["title"] == "2 deals held back for you"
    assert "$20 on Poshmark, ~$32 profit" in sent[0]["body"] and sent[0]["url"] == "/"
    assert marked == ["a", "b"]


@pytest.mark.parametrize("title,hit", [
    ("Barbour International Grange Waterproof Hooded Jacket Boys 2-3 Years Black EUC!", True),
    ("Patagonia fleece girls size 10", True),
    ("Carhartt jacket 4T", True),
    ("Polo Ralph Lauren cable knit youth XL", True),
    ("Kids Patagonia Synchilla 12 months", True),
    ("Vintage Beastie Boys tee single stitch XL", False),
    ("Spice Girls 1997 tour shirt", False),
    ("Levi's 501 32x30 made in USA", False),
    ("Carhartt J97 jacket size 2XL", False),
    ("Arc'teryx Beta AR 10 year old shell", False),
])
def test_kids_sizes_excluded(title, hit):
    s = Search(id="s", user_id="u", label="x", brand="", keywords="", max_price=100)
    assert (filters.excluded(s, L(title=title)) == "children's size") == hit


@pytest.mark.parametrize("title,brand,q", [
    ("Carhartt J97 Duck Detroit Jacket Mens XL EUC", "Carhartt", "carhartt j97 duck detroit jacket"),
    ("Levi's Vintage 501 Jeans 32x30 Made in USA", "Levi's", "levi's vintage 501 jeans made usa"),
    ("The North Face 700 Nuptse Puffer 2XL NWT", "The North Face", "the north face 700 nuptse puffer"),
])
def test_item_query(title, brand, q):
    assert comps.item_query(title, brand) == q


def test_item_comps_rescore_and_drop(monkeypatch):
    import job.run as run
    s = Search(id="s", user_id="u", label="c", brand="Carhartt", keywords="jacket", category="outerwear",
               max_price=60, min_profit=20)
    cheap_basic = run.Candidate(s, L(site_listing_id="1", title="Carhartt basic jacket", price=30),
                                score.score_listing(L(price=30), s, 74.0, {}), True)
    detroit = run.Candidate(s, L(site_listing_id="2", title="Carhartt J97 Detroit jacket", price=30),
                            score.score_listing(L(price=30), s, 74.0, {}), True)
    prices = {"carhartt basic jacket": [40, 42, 45, 38, 41, 44], "carhartt j97 detroit jacket": [150, 160, 140, 155, 170]}
    monkeypatch.setattr(run.ebay, "fetch_comp_prices", lambda sess, search, q, **kw: prices[q])
    out = run.refine_with_item_comps(None, [cheap_basic, detroit], {})
    assert [c.listing.site_listing_id for c in out] == ["2"]          # basic one no longer clears $20
    assert out[0].score.comp_basis == "listing" and out[0].score.comp_n == 5 and out[0].score.comp_price > 120


@pytest.mark.parametrize("old,new,action,expect", [
    (45, 30, None, True),
    (45, 42, None, False),        # $3 but under 10%
    (20, 17.5, None, False),      # 12.5% but under $3
    (45, 30, "saved", True),
    (45, 30, "dismissed", False),
    (45, 30, "bought", False),
])
def test_price_dropped(old, new, action, expect):
    import job.run as run
    assert run.price_dropped({"price": old, "action": action}, L(price=new)) is expect


@pytest.mark.parametrize("title,hit", [
    ("•Hardcover “The story of the Burberry Trench", True),
    ("Gucci dust bag only", True),
    ("Burberry paper shopping bag", True),
    ("Supreme box logo hoodie L", False),
    ("Carhartt WIP book bag backpack", False),
    ("Patagonia patch logo fleece", False),
    ("Stussy sticker pack", True),
    ("Barbour Bedale wax jacket 40", False),
])
def test_non_apparel(title, hit):
    s = Search(id="s", user_id="u", label="x", brand="", keywords="", max_price=100)
    assert (filters.excluded(s, L(title=title)) == "not clothing") is hit


def test_recap_due_sunday_evening_once_a_week():
    import job.run as run
    sun_7pm_london = datetime(2026, 12, 20, 19, 23, tzinfo=timezone.utc)
    st = {"timezone": "Europe/London"}
    assert run.recap_due(st, sun_7pm_london)
    assert not run.recap_due(st, sun_7pm_london - timedelta(days=1))            # Saturday
    assert not run.recap_due(st, sun_7pm_london.replace(hour=12))               # Sunday lunchtime
    assert not run.recap_due({**st, "last_recap_at": "2026-12-20T18:23:00+00:00"}, sun_7pm_london)
    assert run.recap_due({**st, "last_recap_at": "2026-12-13T18:23:00+00:00"}, sun_7pm_london)


def test_recap_message():
    import job.run as run
    deals = [{"title": "Barbour Bedale", "price": 40, "est_profit": 64, "site": "poshmark", "signals": []},
             {"title": "x", "price": 10, "est_profit": 12, "site": "ebay", "signals": []}]
    sold = [{"title": "Plaid", "price": 20, "shipping_cost": 8, "paid": None, "sold_price": 70, "category": "outerwear"}]
    head, body = run.recap_message(deals, sold, {"fee_pct": 13})
    assert head == "Your week: 2 deals found"
    assert "You sold 1 flip for ~$21 profit." in body and "Barbour Bedale for $40 on Poshmark (~$64 profit)" in body
    assert run.recap_message([], [], {}) is None


@pytest.mark.parametrize("wanted,title,size_field,ok,verified", [
    ("M, L", "Patagonia fleece", "L", True, True),
    ("M, L", "Patagonia fleece", "XL", False, True),
    ("M, L", "Patagonia fleece size medium", None, True, True),
    ("M, L", "Patagonia fleece size XS", None, False, True),
    ("M, L", "Patagonia fleece", None, True, False),
    ("M / L / XL", "Patagonia fleece", "XL", True, True),
    ("32, 34", "Levis 501 34x32", None, True, True),
    ("32, 34", "Levis 501 36x32", None, False, True),
    ("32x30", "Levis 501", "32x30", True, True),
])
def test_several_sizes(wanted, title, size_field, ok, verified):
    s = Search(id="s", user_id="u", label="l", brand="Patagonia", size=wanted, max_price=60)
    assert filters.size_matches(s, L(title=title, size=size_field)) == (ok, verified)


def test_sizes_property():
    assert Search(id="s", user_id="u", label="l", brand="b", size="M, L / XL").sizes == ["M", "L", "XL"]
    assert Search(id="s", user_id="u", label="l", brand="b", size="32x30").sizes == ["32x30"]
    assert Search(id="s", user_id="u", label="l", brand="b", size=" ").sizes == []


def test_kids_department_and_size_field_excluded():
    s = Search(id="s", user_id="u", label="l", brand="Carhartt", max_price=60)
    # the real one that slipped through: "Kid 3Y", size 3T, Poshmark department Kids
    assert filters.excluded(s, L(title="Kid 3Y", size="3T", raw={"department": {"display": "Kids"}})) == "children's size"
    assert filters.excluded(s, L(title="Carhartt hooded jacket", raw={"department": {"display": "Kids"}})) == "children's size"
    assert filters.excluded(s, L(title="Carhartt hooded jacket", size="4T")) == "children's size"
    assert filters.excluded(s, L(title="Carhartt hooded jacket", size="10Y")) == "children's size"
    assert filters.excluded(s, L(title="Carhartt jacket boys 3Y")) == "children's size"
    assert filters.excluded(s, L(title="Carhartt Kids hoodie")) == "children's size"
    assert filters.excluded(s, L(title="Carhartt hooded jacket", size="M", raw={"department": {"display": "Men"}})) is None
    assert filters.excluded(s, L(title="Carhartt Y2K jacket", size="L")) is None
    assert filters.excluded(s, L(title="Vintage kid leather gloves Carhartt", size="M")) is None


def test_ai_spotting_kids_clothes_drops_the_deal():
    from job.scoring import score as scoring
    assert scoring.ai_says_kids({"exact_model": "Toddler fleece-lined active jacket", "one_line_reason": "x"})
    assert scoring.ai_says_kids({"exact_model": "", "one_line_reason": "Youth size hoodie, clean logo"})
    assert not scoring.ai_says_kids({"exact_model": "J97 Detroit", "one_line_reason": "Kid leather trim, adult size L"})
    assert not scoring.ai_says_kids({"exact_model": "Covert Cardigan", "one_line_reason": "Corporate embroidery"})


def test_min_gap_skips_a_second_scan_in_the_same_hour(monkeypatch):
    """Two schedulers (GitHub's cron and the backup dispatcher) may both fire: only one scans per hour."""
    import argparse
    from job import run as runmod

    class FakeDB:
        def __init__(self, dry_run=False):
            pass

        def minutes_since_last_run(self):
            return 12.0

        def searches(self, *_):
            raise AssertionError("should have skipped before fetching anything")

    monkeypatch.setattr(runmod, "DB", FakeDB)
    args = argparse.Namespace(dry_run=False, site=None, search=None, no_ai=True, ai=False, runner="t", min_gap=40)
    assert runmod.run(args) == 0
    FakeDB.minutes_since_last_run = lambda self: 55.0
    with pytest.raises(AssertionError, match="skipped"):
        runmod.run(args)


@pytest.mark.parametrize("title,hit", [
    ("NWOT Barbour sage green hood", True),        # the real one: a detachable hood comped as a $170 jacket
    ("Barbour zip-in liner", True),
    ("Barbour quilted liner vest only", True),
    ("Arc'teryx replacement hood", True),
    ("Barbour Bedale wax jacket with hood", False),
    ("Barbour hooded wax jacket", False),
    ("Carhartt hoodie", False),
    ("Barbour jacket with zip-in liner", False),
    ("Barbour knitted jumper with hood", False),     # UK word for a sweater
])
def test_parts_sold_alone_are_not_the_garment(title, hit):
    s = Search(id="s", user_id="u", label="l", brand="Barbour", keywords="wax jacket", category="outerwear", max_price=80)
    assert (filters.excluded(s, L(title=title)) == "a part, not the garment") == hit


def test_ai_says_not_the_searched_item():
    from job.scoring import score as scoring
    assert scoring.ai_says_wrong_item({"matches_search": False})
    assert not scoring.ai_says_wrong_item({"matches_search": True})
    assert not scoring.ai_says_wrong_item({})  # older verdicts without the field


def test_sibling_comps_price_against_the_same_model():
    s = Search(id="s", user_id="u", label="a", brand="Arc'teryx", keywords="jacket", category="outerwear", max_price=120)
    shells = [L(site_listing_id=f"s{i}", title=f"Arc'teryx Beta AR shell jacket {i}", price=p) for i, p in enumerate([250, 280, 300, 320, 260, 240, 310, 290])]
    fleeces = [L(site_listing_id=f"f{i}", title=f"Arc'teryx Kyanite fleece jacket {i}", price=p) for i, p in enumerate([80, 90, 85, 95, 100])]
    peers = shells + fleeces
    search_median = comps.median_active([p.price for p in peers])[0]
    me = L(site_listing_id="me", title="Arc'teryx Kyanite fleece jacket womens M", price=45)
    med, n, word = comps.sibling_comp(me, peers, s, search_median)
    assert word in ("kyanite", "fleece") and med == 90.0 and n == 5
    # raising above the search median needs 8: five pricey siblings aren't enough...
    rare = [L(site_listing_id=f"r{i}", title=f"Arc'teryx Alpha SV jacket {i}", price=p) for i, p in enumerate([600, 650, 700, 620, 680])]
    me2 = L(site_listing_id="me2", title="Arc'teryx Alpha SV jacket L", price=110)
    assert comps.sibling_comp(me2, peers + rare, s, search_median) is None
    # ...eight are
    assert comps.sibling_comp(me, peers, s, search_median)[2] != "beta"
    me3 = L(site_listing_id="me3", title="Arc'teryx Beta AR shell jacket M", price=110)
    assert comps.sibling_comp(me3, peers, s, search_median)[:2] == (285.0, 8)


def test_selling_on_poshmark_the_buyer_pays_shipping():
    ebay_seller = score.score_listing(L(shipping_cost=None), S, 80.0, {"fee_pct": 13, "resale_platform": "ebay"})
    posh_seller = score.score_listing(L(shipping_cost=None), S, 80.0, {"fee_pct": 20, "resale_platform": "poshmark"})
    # eBay: 80 - 20 - 12 in - 12 out - 10.40 fees; Poshmark: no shipping out, 20% fees
    assert ebay_seller.est_profit == 25.6
    assert posh_seller.est_profit == 32.0


@pytest.mark.parametrize("title,hit", [
    ("Carhartt dog chore coat size L", True),
    ("Carhartt Dog Jacket Brown Duck", True),
    ("Patagonia fleece for dogs medium", True),
    ("Barbour pet coat", True),
    ("American Girl doll Patagonia jacket", True),
    ("Carhartt Detroit jacket dog walking coat", False),  # a jacket for a person who walks dogs: let it through
    ("Carhartt Watch Hat", False),
])
def test_pet_and_doll_clothes_are_not_flips(title, hit):
    s = Search(id="s", user_id="u", label="l", brand="Carhartt", keywords="jacket", max_price=60)
    assert (filters.excluded(s, L(title=title)) == "not clothing") == hit


def test_sibling_comps_ignore_materials_and_cap_raises():
    s = Search(id="s", user_id="u", label="b", brand="Ralph Lauren", keywords="belt", category="accessories", max_price=60)
    cheap = [L(site_listing_id=f"c{i}", title=f"Ralph Lauren belt brown {i}", price=p) for i, p in enumerate([30, 35, 40, 45, 50, 55, 60, 38])]
    pricey = [L(site_listing_id=f"p{i}", title=f"Ralph Lauren Purple Label leather belt {i}", price=p) for i, p in enumerate([150, 170, 160, 180, 175, 165, 155, 190, 185])]
    peers = cheap + pricey
    search_median = comps.median_active([p.price for p in peers])[0]
    me = L(site_listing_id="me", title="Ralph Lauren Brown Leather Belt", price=35)
    assert comps.sibling_comp(me, peers, s, search_median) is None  # "leather" says nothing about the model
    me2 = L(site_listing_id="me2", title="Ralph Lauren Purple Label belt", price=55)
    med, n, word = comps.sibling_comp(me2, peers, s, 60.0)
    assert word in ("purple", "label") and med == 90.0  # 170 asked, capped at 1.5x the search's 60


@pytest.mark.parametrize("title,desc,hit", [
    ("Ralph Lauren Belted Chambray Shorts", "", True),
    ("Lauren Ralph Lauren floral belted dress", "", True),
    ("Ralph Lauren brown leather belt", "", False),
    ("Ralph Lauren braided belts lot", "", False),
    ("Ralph Lauren belted trench", "comes with the matching belt", False),  # the word itself appears
    ("Polo Ralph Lauren croc embossed", "", False),  # keyword absent altogether: trust the site's match
])
def test_stemmed_search_matches_are_dropped(title, desc, hit):
    s = Search(id="s", user_id="u", label="b", brand="Ralph Lauren", keywords="belt", category="accessories", max_price=60)
    assert (filters.excluded(s, L(title=title, description=desc)) == "a different item") == hit


def test_item_query_handles_curly_apostrophes():
    assert comps.item_query("Arc\u2019teryx Delta fleece jacket", "Arc'teryx").split()[1:] == ["delta", "fleece", "jacket"]


@pytest.mark.parametrize("title,brand,hit", [
    # First live eBay run (2026-12-18): knock-offs named after the brand comped as the real thing.
    ("Old Navy jacket mens Size XXL Carhart Style", "Carhartt", True),
    ("Aberdeen XXL Carhartt Style Jacket Flannel Lined", "Carhartt", True),
    ("Carhartt-style chore coat duck canvas", "Carhartt", True),
    ("Barbour type waxed jacket olive L", "Barbour", True),
    ("Burberry look trench coat beige", "Burberry", True),
    ("Similar to Patagonia fleece pullover", "Patagonia", True),
    ("Like Carhartt Detroit jacket", "Carhartt", True),
    ("Compare to Arc'teryx Beta shell", "Arc'teryx", True),
    # a style number, or "style" about something else, is fine
    ("Carhartt Style #J130 Active Jacket", "Carhartt", False),
    ("Carhartt style J01 Detroit blanket lined", "Carhartt", False),
    ("Carhartt Detroit jacket vintage style", "Carhartt", False),
    ("Barbour Bedale wax jacket made in England", "Barbour", False),
    ("Levi's Type III trucker jacket 70505", "Levi's", False),
    ("Levis type 1 denim jacket", "Levi's", False),
    ("Barbour jacket like new size L", "Barbour", False),
    ("Vintage Paolo Gucci Brown Leather Belt Size 34", "Gucci", True),  # a different, cheaper label
    ("Vintage Gucci GG belt 85", "Gucci", False),
])
def test_brand_lookalikes_are_not_the_brand(title, brand, hit):
    s = Search(id="s", user_id="u", label="x", brand=brand, keywords="", max_price=100)
    assert (filters.excluded(s, L(title=title)) == "not the brand") == hit


@pytest.mark.parametrize("title,hit", [
    ("Stone Island Junior Boys Hooded Full Zip Cotton Jacket", True),
    ("Stone Island Junior overshirt", True),
    ("Polo Ralph Lauren juniors cable knit sweater", False),  # Juniors is a women's department, not kids
])
def test_junior_lines_are_kids(title, hit):
    s = Search(id="s", user_id="u", label="x", brand="", keywords="", max_price=100)
    assert (filters.excluded(s, L(title=title)) == "children's size") == hit


@pytest.mark.parametrize("title,hit", [
    # eBay run 2026-12-18: zip-in liners comped as $210 Burberry trench coats.
    ("Vintage Burberrys Wool Zip In Trench Coat Liner", True),
    ("Vintage Burberrys Trench Coat Wool Liner Olive", True),
    ("Burberry London Trench Coat Zip In Wool Liner Nova Check", True),
    ("Barbour jacket zip-out liner only", True),
    ("Burberry trench coat with zip-out wool liner size 40R", False),
    ("Burberry trench coat w/ liner beige", False),
    ("Burberry trench coat nova check lining size 8", False),
    ("Barbour Bedale wax jacket tartan lining", False),
    # Photo check had to drop these (2026-12-18): liners titled "lining".
    ("Burberrys Black Sleeveless Trench Coat Inner Lining", True),
    ("Trench Coat Lining Zip In", True),
    ("Burberry zip-out lining only beige", True),
    ("Barbour removable lining", True),
    ("Burberry trench coat with zip-out lining", False),
    ("Barbour jacket w/ removable lining size 40", False),
    ("Burberry trench coat quilted lining", False),
    ("Burberry nova check lining jacket", False),
])
def test_garment_liners_sold_alone(title, hit):
    s = Search(id="s", user_id="u", label="x", brand="Burberry", keywords="", max_price=200)
    assert (filters.excluded(s, L(title=title)) == "a part, not the garment") == hit


def test_item_comps_defer_what_they_cannot_reach(monkeypatch):
    """Past the per-run budget a new listing would be stored at the search-wide price (a $20 beanie at a
    $60 'Stussy' median). It's held back instead and comes up again next hour, when it gets its own comp."""
    import job.run as run
    monkeypatch.setattr(run.config, "ITEM_COMPS_PER_RUN", 1)
    s = Search(id="s", user_id="u", label="c", brand="Stussy", keywords="", category="tops", max_price=60, min_profit=10)
    top = run.Candidate(s, L(site_listing_id="1", title="Stussy world tour hoodie", price=20),
                        score.score_listing(L(price=20), s, 100.0, {}), True)
    beanie = run.Candidate(s, L(site_listing_id="2", title="Stussy beanie", price=20),
                           score.score_listing(L(price=25), s, 60.0, {}), True)
    drop = run.Candidate(s, L(site_listing_id="3", title="Stussy tee", price=15),
                         score.score_listing(L(price=15), s, 60.0, {}), True, prior={"price": 25})
    monkeypatch.setattr(run.ebay, "fetch_comp_prices", lambda sess, search, q, **kw: [100, 105, 98, 102, 101])
    out = run.refine_with_item_comps(None, [beanie, top, drop], {})
    assert sorted(c.listing.site_listing_id for c in out) == ["1", "3"]



# ---------- 2026-12-18 scoring round: gender, condition, offers ----------
@pytest.mark.parametrize("title,g", [
    ("Carhartt Women's Crawford Bomber Jacket", "women"),
    ("Carhartt womens jacket pink", "women"),
    ("Barbour ladies Beadnell wax jacket", "women"),
    ("Carhartt Men's Crawford Bomber Jacket", "men"),
    ("Carhartt mens J97 Detroit", "men"),
    ("Carhartt Crawford bomber jacket", None),
    ("Patagonia men's and women's fleece", None),
])
def test_gender_of(title, g):
    assert comps.gender_of(title) == g


@pytest.mark.parametrize("site,raw,title,c", [
    ("ebay", {"condition": "Pre-owned - Good"}, "Carhartt jacket", "used"),
    ("ebay", {"condition": "New with tags"}, "Carhartt jacket", "new"),
    ("ebay", {"condition": "New without tags"}, "Carhartt jacket", "new"),
    ("ebay", {"condition": "New with imperfections"}, "Carhartt jacket", None),
    ("poshmark", {"condition": "nwt"}, "Carhartt jacket", "new"),
    ("poshmark", {"condition": "uln"}, "Carhartt jacket", "used"),
    ("poshmark", {}, "NWT Carhartt jacket", "new"),
    ("poshmark", {}, "Carhartt jacket", None),
])
def test_condition_of(site, raw, title, c):
    assert comps.condition_of(L(site=site, raw=raw, title=title)) == c


def test_comp_prices_match_gender_and_condition(monkeypatch):
    from job.fetchers import ebay
    seen = {}

    def fake_get(sess, params, site="ebay"):
        seen.update(params)
        return {"itemSummaries": [
            {"itemId": "1", "title": "Carhartt Women's Crawford Bomber", "price": {"value": "50"}},
            {"itemId": "2", "title": "Carhartt Crawford Bomber Jacket", "price": {"value": "60"}},
            {"itemId": "3", "title": "Carhartt Men's Crawford Bomber", "price": {"value": "95"}},
        ]}
    monkeypatch.setattr(ebay, "_api_get", fake_get)
    s = Search(id="s", user_id="u", label="c", brand="Carhartt", keywords="jacket", max_price=60)
    assert sorted(ebay.fetch_comp_prices(None, s, "carhartt crawford bomber", gender="women", condition="used")) == [50, 60]
    assert "conditions:{USED}" in seen["filter"]
    assert sorted(ebay.fetch_comp_prices(None, s, "carhartt crawford bomber", gender="men", condition="new")) == [60, 95]
    assert "conditions:{NEW}" in seen["filter"]
    ebay.fetch_comp_prices(None, s, "carhartt crawford bomber")
    assert "conditions" not in seen["filter"]


def test_search_wide_comps_use_used_items(monkeypatch):
    """The search-wide price is a fallback for any listing: used comps keep it conservative (NWT asks run high)."""
    import job.run as run
    calls = []
    monkeypatch.setattr(run.ebay, "fetch_comp_items", lambda sess, search, q=None, **kw: calls.append(kw) or [])
    monkeypatch.setattr(run.ebay, "brand_values", lambda sess, search: [])
    monkeypatch.setattr(run.ebay, "configured", lambda: True)

    class DB:
        def comp(self, _):
            return None

        def save_comp(self, *a):
            pass

        def watch_sample(self, *a):
            return [], []

        def watch_add(self, rows):
            pass
    run.get_comp(DB(), None, S, [], True, run.RunStats())
    assert calls and calls[0].get("condition") == "used"
    run.get_comp(DB(), None, CASE, [], True, run.RunStats())   # phone cases mostly sell new: any condition
    assert calls[1].get("condition") is None


def test_search_comps_drop_brand_filter_when_it_finds_too_few(monkeypatch):
    """eBay's Brand filter can come back empty ("Saint Laurent belt buckle" -> only "Yves Saint Laurent", 0 hits):
    price against the plain search then, rather than having no comp at all."""
    import job.run as run
    from job.fetchers.ebay import CompItem
    calls = []

    def fetch(sess, search, q=None, **kw):
        calls.append(kw.get("brands"))
        return [] if kw.get("brands") else [CompItem(p, str(i), "t", "1", "Belts") for i, p in enumerate([50, 60, 70, 80, 90, 100])]
    monkeypatch.setattr(run.ebay, "fetch_comp_items", fetch)
    monkeypatch.setattr(run.ebay, "brand_values", lambda sess, search: ["Yves Saint Laurent"])
    saved = []

    class DB:
        def comp(self, _):
            return None

        def save_comp(self, sid, c):
            saved.append(c)

        def watch_sample(self, *a):
            return [], []

        def watch_add(self, rows):
            pass
    c = run.get_comp(DB(), None, S, [], True, run.RunStats())
    assert calls == [["Yves Saint Laurent"], None]
    assert c.median == 75 and c.n == 6 and c.brands == [] and c.source == "ebay"


def test_best_offer_flag_is_not_a_signal_but_obo_text_is():
    """Almost every eBay listing has Best Offer on: it says nothing about the seller. 'OBO' in their own words does."""
    sc, hits = signals.compute(L(accepts_offers=True, listed_at=NOW), "Patagonia", now=NOW)
    assert "open_to_offers" not in hits and "best_offer" in hits and sc == 0
    sc, hits = signals.compute(L(title="Patagonia Synchilla fleece M OBO", listed_at=NOW), "Patagonia", now=NOW)
    assert "open_to_offers" in hits and sc == 15


@pytest.mark.parametrize("sigs,disc,ai,profit,expect_cap", [
    (["open_to_offers"], 60, None, 40, None),
    (["ai_suspect"], 80, 20, 90, 25),
    (["ai_flaws", "few_photos"], 80, 70, 90, 60),
])
def test_rescore_stored_row(sigs, disc, ai, profit, expect_cap):
    sig_score, deal = score.rescore(disc, sigs, ai, profit)
    assert sig_score == min(100, sum(config.SIGNAL_POINTS.get(s, 0) for s in sigs))
    full = score.combine(disc, sig_score, ai, profit)
    assert deal == (min(full, expect_cap) if expect_cap else full)


def test_photo_check_rejects_are_remembered(monkeypatch):
    """A listing the photo check threw out (a puffer in a wax-jacket search) isn't stored, so it used to come back
    as new every hour and cost another AI call. Rejects are kept in their own table and skipped next time."""
    from job.db import DB
    db = DB.__new__(DB)
    db.enabled, db.dry_run = True, False
    writes, gets = [], []
    db._write = lambda method, table, body=None, params=None, prefer="": writes.append((method, table, body, params)) or []
    db._get = lambda table, params: gets.append((table, params)) or [{"site_listing_id": "111"}]

    db.save_rejected("u1", "ebay", "111", "not the searched item")
    method, table, body, params = writes[0]
    assert (method, table) == ("POST", "rejected_listings")
    assert body == {"user_id": "u1", "site": "ebay", "site_listing_id": "111", "reason": "not the searched item",
                    "price": None}

    assert set(db.rejected("u1", "ebay", ["111", "222"])) == {"111"}
    table, params = gets[0]
    assert table == "rejected_listings" and params["user_id"] == "eq.u1" and params["site"] == "eq.ebay"


# ---------- non-clothing searches ("other"), e.g. Heather's Wildflower phone case ----------
CASE = Search(id="s", user_id="u", label="w", brand="Wildflower", keywords="case iphone 15 pro max",
              category="other", max_price=15, min_profit=5)


@pytest.mark.parametrize("title,why", [
    ("Wildflower Case iPhone 15 Pro Max Baby Pink Floral", None),       # 'baby' is a colour here
    ("Wildflower case iPhone 15 Pro Max with sticker", None),           # stickers aren't 'not clothing' here
    ("Wildflower iPhone 15 Pro Max case kids collection", None),        # no children's sizing for cases
    ("Wildflower case iPhone 15 Pro Max liner", None),                  # no garment-part rules either
    ("Wildflower style case iPhone 15 Pro Max", "not the brand"),       # look-alikes still out
    ("Lot of 3 Wildflower cases iPhone 15 Pro Max", "lot of"),          # bundles still out
    ("Wildflower case iPhone 15 Pro Max replica", "replica"),
])
def test_non_clothing_search_skips_clothing_only_filters(title, why):
    assert filters.excluded(CASE, L(title=title)) == why


def test_clothing_search_still_drops_baby():
    s = Search(id="s", user_id="u", label="p", brand="Patagonia", keywords="fleece", category="outerwear", max_price=45)
    assert filters.excluded(s, L(title="Patagonia baby fleece")) == "baby"


def test_non_clothing_shipping_default():
    assert score.shipping_estimate("other") == 6


def test_ebay_scopes_non_clothing_to_the_brand(monkeypatch):
    """Outside clothing, 'wildflower' also matches every floral case on eBay. eBay's own refinements name the
    query's category and its Brand values: listings and comps are held to those."""
    from job.fetchers import ebay
    calls = []

    def fake_get(sess, params, site="ebay"):
        calls.append(params)
        if "ASPECT_REFINEMENTS" in params.get("fieldgroups", ""):
            return {"refinement": {"dominantCategoryId": "20349", "aspectDistributions": [
                {"localizedAspectName": "Color", "aspectValueDistributions": [{"localizedAspectValue": "Pink", "matchCount": 9}]},
                {"localizedAspectName": "Brand", "aspectValueDistributions": [
                    {"localizedAspectValue": "Unbranded", "matchCount": 8914},
                    {"localizedAspectValue": "Wildflower", "matchCount": 3685},
                    {"localizedAspectValue": "Wildflower Cases", "matchCount": 40},
                    {"localizedAspectValue": "OtterBox", "matchCount": 13}]}]}}
        return {"itemSummaries": []}
    monkeypatch.setattr(ebay, "_api_get", fake_get)
    ebay._scopes.clear()
    ebay.fetch(None, CASE)
    ebay.fetch_comp_prices(None, CASE)
    ebay.fetch_comp_prices(None, CASE, "wildflower orchid case")
    looks = [p for p in calls if "fieldgroups" in p]
    searches = [p for p in calls if "fieldgroups" not in p]
    assert len(looks) == 1                                  # looked up once, then reused
    assert len(searches) == 3
    for p in searches:
        assert p["category_ids"] == "20349"
        assert p["aspect_filter"] == "categoryId:20349,Brand:{Wildflower|Wildflower Cases}"
    calls.clear()
    ebay.fetch(None, S)
    ebay.fetch_comp_prices(None, S)
    assert all(p["category_ids"] == ebay.CLOTHING_CATEGORY for p in calls)


def test_photo_check_wording_and_kids_rule_follow_the_type():
    import job.run as run
    assert "clothing" not in run.ai_item_phrase(CASE) and "adult" not in run.ai_item_phrase(CASE)
    assert "adult" in run.ai_item_phrase(S)
    kid_verdict = {"exact_model": "Kids floral case", "one_line_reason": "for a child's phone"}
    assert run.ai_drops(S, kid_verdict) and not run.ai_drops(CASE, kid_verdict)
    assert run.ai_drops(CASE, {"matches_search": False})


# ---------- item-comp backlog: remember what an item comp priced out ----------
class RejectsDB:
    def __init__(self):
        self.saved = []

    def save_rejected(self, user_id, site, site_listing_id, reason, price=None):
        self.saved.append((user_id, site, site_listing_id, reason, price))


def test_item_comp_drops_are_remembered(monkeypatch):
    """A listing its own eBay comp prices below min profit used to be dropped unrecorded, so next hour it was 'new'
    again, took the same item-comp slot, and the held-back backlog never drained (59 -> 50 -> 48 over three runs).
    The drop is remembered with the price it was judged at; held listings and keepers aren't."""
    import job.run as run
    monkeypatch.setattr(run.config, "ITEM_COMPS_PER_RUN", 2)
    s = Search(id="s", user_id="u", label="c", brand="Carhartt", keywords="jacket", category="outerwear",
               max_price=60, min_profit=20)
    basic = run.Candidate(s, L(site_listing_id="1", title="Carhartt basic jacket", price=30),
                          score.score_listing(L(price=30), s, 90.0, {}), True)
    detroit = run.Candidate(s, L(site_listing_id="2", title="Carhartt J97 Detroit jacket", price=30),
                            score.score_listing(L(price=30), s, 80.0, {}), True)
    later = run.Candidate(s, L(site_listing_id="3", title="Carhartt chore coat", price=30),
                          score.score_listing(L(price=30), s, 60.0, {}), True)
    prices = {"carhartt basic jacket": [40, 42, 45, 38, 41, 44], "carhartt j97 detroit jacket": [150, 160, 140, 155, 170]}
    monkeypatch.setattr(run.ebay, "fetch_comp_prices", lambda sess, search, q, **kw: prices[q])
    db = RejectsDB()
    out = run.refine_with_item_comps(None, [basic, detroit, later], {}, db=db)
    assert [c.listing.site_listing_id for c in out] == ["2"]
    assert db.saved == [("u", "ebay", "1", run.BELOW_MIN_PROFIT, 30)]


def test_item_comp_drop_of_a_price_cut_is_remembered_too(monkeypatch):
    """A stored listing whose cut still isn't enough after its item comp would be re-priced every hour (its stored
    price never changes), so it's remembered at the new price as well."""
    import job.run as run
    s = Search(id="s", user_id="u", label="c", brand="Carhartt", keywords="jacket", category="outerwear",
               max_price=60, min_profit=20)
    cut = run.Candidate(s, L(site_listing_id="9", title="Carhartt basic jacket", price=30),
                        score.score_listing(L(price=30), s, 90.0, {}), True, prior={"id": "x", "price": 45})
    monkeypatch.setattr(run.ebay, "fetch_comp_prices", lambda sess, search, q, **kw: [40, 42, 45, 38, 41, 44])
    db = RejectsDB()
    assert run.refine_with_item_comps(None, [cut], {}, db=db) == []
    assert db.saved == [("u", "ebay", "9", run.BELOW_MIN_PROFIT, 30)]


@pytest.mark.parametrize("reason,judged,now,skip", [
    ("not the searched item", None, 30, True),     # photo-check rejects stay out whatever the price
    ("children's", None, 5, True),
    ("below min profit", 30, 30, True),            # same price: same verdict, don't spend another eBay call
    ("below min profit", 30, 28, True),            # a token cut (under 10% / $3) doesn't change it
    ("below min profit", 30, 24, False),           # a real cut: judge it again
    ("below min profit", None, 30, False),         # no price on record: judge it again
])
def test_still_rejected(reason, judged, now, skip):
    import job.run as run
    assert run.still_rejected({"reason": reason, "price": judged}, L(price=now)) is skip


def test_rejects_store_the_price_they_were_judged_at():
    from job.db import DB
    db = DB.__new__(DB)
    db.enabled, db.dry_run = True, False
    writes, gets = [], []
    db._write = lambda method, table, body=None, params=None, prefer="": writes.append((method, table, body, prefer)) or []
    db._get = lambda table, params: gets.append((table, params)) or [{"site_listing_id": "111", "reason": "below min profit", "price": 30}]

    db.save_rejected("u1", "ebay", "111", "below min profit", price=30)
    method, table, body, prefer = writes[0]
    assert body["price"] == 30 and body["reason"] == "below min profit"
    assert "merge-duplicates" in prefer          # a later verdict (new price) replaces the old one

    assert db.rejected("u1", "ebay", ["111"]) == {"111": {"reason": "below min profit", "price": 30}}
    assert "price" in gets[0][1]["select"] and "reason" in gets[0][1]["select"]


# ---------- pricing accuracy (2026-12-21) ----------
TIE_CATS = [{"categoryId": "15662", "categoryName": "Ties"}, {"categoryId": "4250", "categoryName": "Men's Accessories"}]
BELT_COMPS = {"2993": {"name": "Belts", "n": 46}, "15661": {"name": "Belt Buckles", "n": 3}, "169291": {"name": "Bags", "n": 1}}
GUCCI_BELT = Search(id="g", user_id="u", label="Gucci belt", brand="Gucci", keywords="belt", category="accessories",
                    max_price=80, min_profit=10)


def test_a_tie_in_a_belt_search_is_another_category():
    """2026-12-21: 'Vintage Gucci Silk Tie ... Belt Buckle Stripe' was priced as a belt ($58 'profit')."""
    tie = L(title="Vintage Gucci Silk Tie Green Navy Belt Buckle Stripe Made in Italy Mens", raw={"categories": TIE_CATS})
    belt = L(title="Vintage Gucci GG belt", raw={"categories": [{"categoryId": "2993", "categoryName": "Belts"}]})
    buckle = L(title="Gucci GG buckle only", raw={"categories": [{"categoryId": "15661", "categoryName": "Belt Buckles"}]})
    assert comps.off_category(tie, BELT_COMPS)
    assert not comps.off_category(belt, BELT_COMPS)
    assert not comps.off_category(buckle, BELT_COMPS)            # 6% of the comps: a real part of this search
    assert not comps.off_category(L(site="poshmark", raw={}), BELT_COMPS)   # no eBay category to judge by
    assert not comps.off_category(tie, {"2993": {"name": "Belts", "n": 12}})  # too few comps to say
    assert not comps.off_category(tie, {})
    assert comps.common_leafs(BELT_COMPS) == {"2993", "15661"}
    assert comps.common_leafs({}) is None


def test_matching_brands_keeps_the_brand_and_its_lines_not_lookalikes():
    from job.fetchers import ebay
    assert ebay.matching_brands(["Gucci", "Unbranded", "Paolo Gucci", "Coach", "Gucci Vintage"], "Gucci") == ["Gucci", "Gucci Vintage"]
    assert ebay.matching_brands(["Polo Ralph Lauren", "Lauren Ralph Lauren", "Ralph Lauren", "Chaps"], "Ralph Lauren") == [
        "Polo Ralph Lauren", "Lauren Ralph Lauren", "Ralph Lauren"]
    assert ebay.matching_brands(["Stüssy", "Stussy", "Supreme"], "Stussy") == ["Stüssy", "Stussy"]
    assert ebay.matching_brands(["Levi's", "Levi Strauss & Co.", "Wrangler"], "Levi's") == ["Levi's", "Levi Strauss & Co."]
    assert ebay.matching_brands(["Carhartt WIP", "Carhartt", "Odd {Name}"], "Carhartt") == ["Carhartt WIP", "Carhartt"]
    assert ebay.matching_brands(["Gucci"], "") == []


def test_comp_items_filter_by_category_brand_and_leaf(monkeypatch):
    from job.fetchers import ebay
    seen = {}

    def fake_get(sess, params, site="ebay"):
        seen.clear(); seen.update(params)
        return {"itemSummaries": [
            {"itemId": "1", "title": "Gucci GG belt", "price": {"value": "120"}, "leafCategoryIds": ["2993"],
             "categories": [{"categoryId": "2993", "categoryName": "Belts"}]},
            {"itemId": "2", "title": "Gucci silk tie", "price": {"value": "60"}, "leafCategoryIds": ["15662"],
             "categories": [{"categoryId": "15662", "categoryName": "Ties"}]},
        ]}
    monkeypatch.setattr(ebay, "_api_get", fake_get)
    items = ebay.fetch_comp_items(None, GUCCI_BELT, "gucci gg belt", brands=["Gucci", "Gucci Vintage"])
    assert [(i.item_id, i.leaf_id, i.leaf_name) for i in items] == [("1", "2993", "Belts"), ("2", "15662", "Ties")]
    assert seen["category_ids"] == ebay.CLOTHING_CATEGORY
    assert seen["aspect_filter"] == "categoryId:11450,Brand:{Gucci|Gucci Vintage}"
    ebay.fetch_comp_items(None, GUCCI_BELT, "gucci gg belt", category="2993", brands=["Gucci"])
    assert seen["category_ids"] == "2993" and seen["aspect_filter"] == "categoryId:2993,Brand:{Gucci}"
    assert ebay.fetch_comp_prices(None, GUCCI_BELT, "gucci gg belt", leafs={"2993"}) == [120.0]
    assert "aspect_filter" not in seen                      # no brand values: no brand filter


def test_item_comps_look_in_the_listings_own_category(monkeypatch):
    import job.run as run
    calls = []
    monkeypatch.setattr(run.ebay, "fetch_comp_prices",
                        lambda sess, search, q, **kw: calls.append(kw) or [100, 104, 98, 102, 101, 99])
    sc = comps.SearchComp(median=100, n=50, categories=BELT_COMPS, brands=["Gucci"])
    on_ebay = run.Candidate(GUCCI_BELT, L(title="Gucci GG belt 90", price=30,
                                         raw={"categories": [{"categoryId": "2993", "categoryName": "Belts"}]}),
                            score.score_listing(L(price=30), GUCCI_BELT, 85.0, {}), True)
    on_posh = run.Candidate(GUCCI_BELT, L(site="poshmark", site_listing_id="p", title="Gucci GG belt 90", price=30),
                            score.score_listing(L(price=30), GUCCI_BELT, 85.0, {}), True)
    run.refine_with_item_comps(None, [on_ebay, on_posh], {}, search_comps={"g": sc})
    by_cat = {kw["category"]: kw for kw in calls}
    assert by_cat["2993"]["brands"] == ["Gucci"] and by_cat["2993"]["leafs"] is None
    assert by_cat[None]["leafs"] == {"2993", "15661"}       # Poshmark: the categories the search's comps are in


def test_spread_and_low_end_profit():
    p25, med, p75, n = comps.spread([60, 70, 80, 90, 100, 110, 120])
    assert (p25, med, p75, n) == (75.0, 90.0, 105.0, 7)
    assert comps.spread([10, 20])[:3] == (None, None, None)
    sc = score.score_listing(L(price=40, shipping_cost=0), S, 90.0, {"fee_pct": 13}, low=50.0, high=110.0, factor=0.85)
    assert sc.comp_low == 50.0 and sc.comp_high == 110.0 and sc.comp_factor == 0.85
    assert sc.profit_low == pytest.approx(50 - 40 - 12 - 6.5)
    assert "wide_range" in sc.signals and not score.alertable(sc)
    tight = score.score_listing(L(price=20, shipping_cost=0), S, 90.0, {"fee_pct": 13}, low=80.0, high=100.0)
    assert "wide_range" not in tight.signals and score.alertable(tight)
    unknown = score.score_listing(L(price=40, shipping_cost=0), S, 90.0, {"fee_pct": 13})
    assert unknown.profit_low is None and score.alertable(unknown)   # no range known: no veto


def test_wide_range_is_recomputed_not_carried():
    sc = score.score_listing(L(price=40, shipping_cost=0), S, 90.0, {}, low=50.0)
    assert sc.signals.count("wide_range") == 1
    score.set_range(sc, L(price=40, shipping_cost=0), 85.0, 95.0, 0, 12, 13)
    assert "wide_range" not in sc.signals


def test_search_comp_price_uses_its_factor():
    c = comps.SearchComp(median=100, n=30, p25=80, p75=120, factor=0.9)
    assert (c.price, c.low, c.high) == (90.0, 72.0, 108.0)
    assert comps.SearchComp(median=100).price == 85.0
    assert comps.SearchComp().price is None


def test_calibrated_factor_needs_sold_data_and_leans_on_the_default():
    asks = [float(x) for x in range(50, 150)]                       # median 99.5
    assert comps.calibrated_factor(asks, [60.0] * 5) == (0.85, 5)    # too few sold: default
    f, n = comps.calibrated_factor(asks, [70.0] * 20)                # sold ones asked ~70% of the median
    raw = 70 / 99.5 * 0.95
    assert n == 20 and f == pytest.approx((20 * raw + 20 * 0.85) / 40, abs=1e-3)
    f_many, _ = comps.calibrated_factor(asks, [70.0] * 200)          # lots of data: close to what it says
    assert abs(f_many - raw) < abs(f - raw)
    assert comps.calibrated_factor(asks, [500.0] * 50)[1] == 0       # sold "prices" outside the comps don't count
    assert comps.calibrated_factor([], []) == (0.85, 0)
    lo, hi = config.CALIBRATION_BOUNDS
    assert lo <= comps.calibrated_factor(asks, [149.0] * 500)[0] <= hi


def test_get_comp_keeps_categories_brands_and_records_comps_to_watch(monkeypatch):
    import job.run as run
    from job.fetchers.ebay import CompItem
    items = [CompItem(float(p), f"v1|{p}|0", f"Gucci belt {p}", "2993", "Belts") for p in range(60, 160, 4)]
    items.append(CompItem(80.0, "v1|tie|0", "Gucci tie", "15662", "Ties"))
    monkeypatch.setattr(run.ebay, "fetch_comp_items", lambda sess, search, **kw: items)
    monkeypatch.setattr(run.ebay, "brand_values", lambda sess, search: ["Gucci"])
    saved, watched = [], []

    class DB:
        def comp(self, _):
            return {"computed_at": datetime.now(timezone.utc).isoformat(), "source": "ebay", "median_active_price": 90,
                    "sample_size": 40, "categories": None}       # fresh, but from before categories were kept

        def save_comp(self, sid, c):
            saved.append(c)

        def watch_sample(self, q, days):
            assert q == "gucci belt"
            return [], []

        def watch_add(self, rows):
            watched.extend(rows)
    c = run.get_comp(DB(), None, GUCCI_BELT, [], True, run.RunStats())
    assert saved and c.categories["2993"] == {"name": "Belts", "n": 25} and c.categories["15662"]["n"] == 1
    assert c.brands == ["Gucci"] and c.factor == 0.85 and c.p25 < c.median < c.p75
    assert len(watched) == config.WATCH_COMPS_PER_SEARCH
    assert {r["kind"] for r in watched} == {"comp"} and {r["query"] for r in watched} == {"gucci belt"}
    prices = sorted(r["ask"] for r in watched)
    assert prices[0] == 60 and prices[-1] >= 140                     # spread across the price range


def test_comp_row_round_trip():
    import job.run as run
    c = run.comp_from_row({"median_active_price": "90.00", "sample_size": 40, "p25": "70", "p75": None,
                           "sold_factor": "0.910", "categories": BELT_COMPS, "brands": ["Gucci"], "source": "ebay"})
    assert (c.median, c.n, c.p25, c.p75, c.factor, c.brands) == (90.0, 40, 70.0, None, 0.91, ["Gucci"])
    assert run.comp_from_row({"median_active_price": None, "sample_size": 0}).factor == 0.85


@pytest.mark.parametrize("item,status", [
    ({"price": {"value": "39.99"}, "itemEndDate": "2026-12-20T10:41:26.000Z",
      "estimatedAvailabilities": [{"estimatedAvailabilityStatus": "OUT_OF_STOCK", "estimatedSoldQuantity": 1}]}, "sold"),
    ({"price": {"value": "20"}, "itemEndDate": "2026-12-18T17:48:15.000Z",
      "estimatedAvailabilities": [{"estimatedAvailabilityStatus": "IN_STOCK", "estimatedSoldQuantity": 0}]}, "ended"),
    ({"price": {"value": "80"}, "estimatedAvailabilities": [{"estimatedAvailabilityStatus": "IN_STOCK",
                                                              "estimatedSoldQuantity": 0}]}, "active"),
    ({"price": {"value": "80"}, "itemEndDate": "2099-01-01T00:00:00.000Z",
      "estimatedAvailabilities": [{"estimatedAvailabilityStatus": "IN_STOCK"}]}, "active"),   # ends in the future
])
def test_ebay_sold_status(item, status):
    from job.fetchers import ebay
    assert ebay.parse_status(item)["status"] == status


@pytest.mark.parametrize("d,status", [
    ({"price": 20, "inventory": {"status": "available", "size_quantities": [{"quantity_sold": 0}]}}, "active"),
    ({"price": 20, "inventory": {"status": "sold_out", "status_changed_at": "2026-12-20T10:00:00-08:00"}}, "sold"),
    ({"price": 20, "inventory": {"status": "available", "size_quantities": [{"quantity_sold": 1}]}}, "sold"),
    ({"price": 20, "inventory": {"status": "not_for_sale"}}, "ended"),
    ({"data": {"price": 20, "inventory": {"status": "sold_out"}}}, "sold"),
])
def test_poshmark_sold_status(d, status):
    from job import watch
    assert watch.parse_posh(d)["status"] == status


def test_watch_checks_again_then_calls_it_unsold():
    from job import watch
    first = datetime(2026, 12, 1, tzinfo=timezone.utc)
    row = {"first_seen_at": first.isoformat(), "checks": 0, "ask": 50}
    p = watch.next_state(row, {"status": "active"}, first + timedelta(days=10))
    assert p["checks"] == 1 and "status" not in p and p["next_check_at"].startswith("2026-12-31")
    p = watch.next_state({**row, "checks": 1}, {"status": "active"}, first + timedelta(days=30))
    assert p["status"] == "unsold"
    p = watch.next_state(row, {"status": "sold", "price": 45.0, "ended_at": "x"}, first + timedelta(days=10))
    assert p["status"] == "sold" and p["sold_price"] == 45.0
    p = watch.next_state(row, {"status": "sold", "price": None}, first + timedelta(days=10))
    assert p["sold_price"] == 50                                   # no price given: what it asked
    assert watch.next_state(row, {"status": "gone"}, first + timedelta(days=10))["status"] == "gone"


@pytest.mark.parametrize("name,kind", [
    ("Belts", "belts"), ("Belt Buckles", "belts"), ("Ties", "ties"), ("Women's Bags & Handbags", "bags"),
    ("Wallets & Coin Purses", "bags"), ("Hats", "hats"), ("Athletic Shoes", "shoes"), ("Heels", "shoes"),
    ("Swimwear", "swim"), ("Coats, Jackets & Vests", "outerwear"), ("Activewear Jackets", "outerwear"),
    ("Jeans", "bottoms"), ("Activewear Shorts", "bottoms"), ("Shorts", "bottoms"), ("T-Shirts", "tops"),
    ("Hoodies & Sweatshirts", "tops"), ("Sweatshirts & Hoodies", "tops"), ("Sweaters", "tops"), ("Polos", "tops"),
    ("Activewear Tops", "tops"), ("Jumpers", "tops"), ("Dresses", "dresses"), ("Dress Shirts", "tops"), ("Scarves & Wraps", "scarves"),
    (None, None), ("Collectibles", None),
])
def test_kind_of_category(name, kind):
    assert comps.kind_of(name) == kind


def test_mens_and_womens_categories_of_one_kind_are_the_same_kind():
    """Dry run 2026-12-21: by category id, women's sweaters were 'another category' in a men's-heavy sweater search."""
    cats = {"11484": {"name": "Sweaters", "n": 70}, "63866": {"name": "Sweaters", "n": 1},
            "57990": {"name": "Casual Button-Down Shirts", "n": 10}}
    womens = L(raw={"categories": [{"categoryId": "63866", "categoryName": "Sweaters"}]})
    assert not comps.off_category(womens, cats)
    shorts = L(raw={"categories": [{"categoryId": "15689", "categoryName": "Shorts"}]})
    assert comps.off_category(shorts, cats)


def _off_kind_candidate(run, price=30.0):
    tie = L(site_listing_id="tie", title="Vintage Gucci Silk Tie Belt Buckle Stripe", price=price, raw={"categories": TIE_CATS})
    sc = score.score_listing(tie, GUCCI_BELT, 85.0, {})
    sc.signals.append(run.OTHER_CATEGORY_SIGNAL)
    return run.Candidate(GUCCI_BELT, tie, sc, True)


def test_off_kind_listing_without_its_own_comps_is_dropped_and_remembered(monkeypatch):
    import job.run as run
    monkeypatch.setattr(run.ebay, "fetch_comp_prices", lambda sess, search, q, **kw: [20, 25])   # too few
    db = RejectsDB()
    out = run.refine_with_item_comps(None, [_off_kind_candidate(run)], {}, db=db,
                                     search_comps={"g": comps.SearchComp(median=100, categories=BELT_COMPS)})
    assert out == []
    assert db.saved == [("u", "ebay", "tie", run.OTHER_CATEGORY, 30.0)]


def test_off_kind_listing_priced_on_its_own_kind_can_stay(monkeypatch):
    import job.run as run
    calls = []
    monkeypatch.setattr(run.ebay, "fetch_comp_prices",
                        lambda sess, search, q, **kw: calls.append(kw) or [150, 160, 155, 158, 152])  # a pricey tie
    out = run.refine_with_item_comps(None, [_off_kind_candidate(run)], {}, db=RejectsDB(),
                                     search_comps={"g": comps.SearchComp(median=100, categories=BELT_COMPS)})
    assert calls[0]["category"] == "15662"                   # priced among ties
    assert len(out) == 1 and out[0].score.comp_basis == "listing"
    assert "other_category" not in out[0].score.signals      # cleared once it has its own price


# ---------- designer pieces need a photo check before they alert ----------
def _designer(conf=None, score_=80, brand="Prada", category="accessories", user="u1", sid="s1"):
    s = Search(id=sid, user_id=user, label="x", brand=brand, keywords="bag", category=category)
    sc = Score(comp_price=400, est_resale=400, est_profit=200, discount_pct=70, signal_score=20, signals=[],
               deal_score=score_)
    if conf is not None:
        score.apply_ai(sc, {"authenticity_confidence": conf, "red_flags": [], "condition": "Good"})
    score.mark_unproven(sc, brand, category)
    return run.Candidate(s, Listing("ebay_uk", sid + str(score_), "Prada bag", 27.0, "http://x"), sc)


@pytest.mark.parametrize("conf,signal,alerts", [
    (None, "ai_unchecked", False), (0.1, "ai_suspect", False), (0.4, "ai_unsure", False),
    (0.59, "ai_unsure", False), (0.6, None, True), (0.85, None, True),
])
def test_designer_accessories_alert_only_after_passing_the_photo_check(conf, signal, alerts):
    sc = _designer(conf).score
    assert sc.signals == ([signal] if signal else [])
    assert score.alertable(sc) is alerts


@pytest.mark.parametrize("brand,category,prone", [
    ("Chloé", "accessories", True), ("Salvatore Ferragamo", "accessories", True), ("Prada", "shoes", True),
    ("Burberry", "accessories", True), ("Burberry", "outerwear", False), ("Ralph Lauren", "accessories", False),
    ("Johnstons of Elgin", "accessories", False),
])
def test_fake_prone(brand, category, prone):
    assert score.fake_prone(brand, category) is prone
    assert score.alertable(_designer(brand=brand, category=category).score) is not prone


def test_saved_designer_deal_still_alerts_on_a_price_cut_unless_it_looks_fake():
    assert score.alertable(_designer().score, wanted=True)
    assert not score.alertable(_designer(0.1).score, wanted=True)


def test_marking_twice_does_not_pile_up_and_a_pass_clears_it():
    sc = _designer().score
    score.mark_unproven(sc, "Prada", "accessories")
    assert sc.signals == ["ai_unchecked"]
    score.apply_ai(sc, {"authenticity_confidence": 0.9, "red_flags": [], "condition": "Good"})
    score.mark_unproven(sc, "Prada", "accessories")
    assert sc.signals == []


def test_photo_checks_go_first_to_deals_that_would_alert():
    wide, good, weak = _designer(score_=90), _designer(score_=75), _designer(score_=50)
    for c in (wide, good, weak):
        c.score.signals = []      # as they are before the check
    wide.score.signals = ["wide_range"]
    assert run.check_order([wide, weak, good], {"u1": {"alert_threshold": 70}}) == [good, wide, weak]


def test_waiting_deals_get_leftover_photo_checks(monkeypatch):
    row = {"id": "L1", "site": "ebay", "site_listing_id": "9", "search_id": "s1", "title": "Prada bag", "description": "",
           "price": "100", "url": "u", "image_urls": [], "size": None, "comp_price": "400", "est_profit": "200",
           "discount_pct": "70", "signal_score": 20, "signals": ["ai_unchecked"], "deal_score": 85}
    calls = {"saved": [], "deleted": [], "rejected": []}

    class FakeDB:
        def unchecked_deals(self, user_id, threshold, limit): return [dict(row), dict(row, id="L2")][:limit]
        def add_ai_call(self): pass
        def save_verdict(self, lid, sc): calls["saved"].append((lid, sc.signals))
        def save_rejected(self, *a): calls["rejected"].append(a)
        def delete_listing(self, lid): calls["deleted"].append(lid)

    verdict = {"authenticity_confidence": 0.9, "red_flags": [], "condition": "Good", "matches_search": True}
    monkeypatch.setattr(run.ai, "check", lambda *a, **k: dict(verdict))
    s = _designer().search
    stats = run.RunStats()
    run.recheck_stored(FakeDB(), stats, [s], {"u1": {}}, 0)
    assert stats.ai_calls == 0
    run.recheck_stored(FakeDB(), stats, [s], {"u1": {}}, 1)
    assert stats.ai_calls == 1 and calls["saved"] == [("L1", [])]
    verdict["matches_search"] = False
    run.recheck_stored(FakeDB(), stats, [s], {"u1": {}}, 1)
    assert calls["deleted"] == ["L1"] and len(calls["rejected"]) == 1 and len(calls["saved"]) == 1
