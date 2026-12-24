"""eBay UK: pounds in, dollars out, priced against eBay US, and only for users who buy there. Plus the filters that
came with the designer-brand searches."""
import pytest

from job import config, fx, run
from job.db import DB
from job.fetchers import ebay
from job.models import Listing, Search
from job.push import send as push
from job.scoring import comps, filters, score

JACKET = Search(id="s", user_id="u", label="Barbour", brand="Barbour", keywords="wax jacket", category="outerwear",
                max_price=127, min_profit=30)
RATE = 1.27


def gb_item(**over):
    it = {"itemId": "v1|1|0", "title": "Barbour Bedale Wax Jacket", "price": {"value": "50.00", "currency": "GBP"},
          "shippingOptions": [{"shippingCost": {"value": "3.00", "currency": "GBP"}}],
          "categories": [{"categoryId": "57988", "categoryName": "Coats, Jackets & Waistcoats"}],
          "condition": "Pre-owned - Good", "itemWebUrl": "https://www.ebay.co.uk/itm/1"}
    return {**it, **over}


def L(**kw):
    base = dict(site="ebay", site_listing_id="1", title="Barbour wax jacket", price=20.0, url="u", image_urls=["a"] * 5)
    return Listing(**{**base, **kw})


# ---------- parsing and conversion ----------
def test_gbp_listing_is_converted_and_keeps_its_own_price():
    l = ebay.parse_item(gb_item(), "ebay_uk", RATE)
    assert (l.site, l.price, l.shipping_cost) == ("ebay_uk", 63.5, 3.81)
    assert (l.orig_price, l.orig_currency) == (50.0, "GBP")


def test_currency_must_match_the_marketplace():
    assert ebay.parse_item(gb_item(), "ebay") is None
    assert ebay.parse_item(gb_item(price={"value": "50", "currency": "USD"}), "ebay_uk", RATE) is None


def test_us_listing_has_no_second_price():
    l = ebay.parse_item(gb_item(price={"value": "50", "currency": "USD"},
                                shippingOptions=[{"shippingCost": {"value": "3", "currency": "USD"}}]))
    assert (l.site, l.price, l.shipping_cost, l.orig_price) == ("ebay", 50.0, 3.0, None)


def test_uk_fetch_asks_the_uk_marketplace_with_the_max_price_in_pounds(monkeypatch):
    calls = []
    monkeypatch.setattr(ebay, "_api_get", lambda sess, params, site="ebay": calls.append((params, site)) or
                        {"itemSummaries": [gb_item()]})
    out = ebay.fetch(None, JACKET, "ebay_uk", RATE)
    params, site = calls[0]
    assert site == "ebay_uk" and ebay.MARKETS[site][0] == "EBAY_GB"
    assert "price:[..100.00],priceCurrency:GBP" in params["filter"]   # $127 at 1.27
    assert "itemLocationCountry:GB" in params["filter"]
    assert out[0].price == 63.5


def test_uk_search_uses_uk_words():
    s = Search(id="s", user_id="u", label="j", brand="Jaeger", keywords="cashmere sweater")
    assert ebay.build_query(s, site="ebay_uk") == "Jaeger cashmere jumper"
    assert ebay.build_query(s) == "Jaeger cashmere sweater"
    assert filters.passes_prefilter(s, L(site="ebay_uk", title="Jaeger cashmere jumper"))[0]


class Resp:
    def __init__(self, rate):
        self.rate = rate

    def raise_for_status(self):
        pass

    def json(self):
        return {"rates": {"USD": self.rate}}


@pytest.mark.parametrize("answer,want", [(1.31, 1.31), (131.0, config.GBP_USD_FALLBACK), (None, config.GBP_USD_FALLBACK)])
def test_exchange_rate_is_fetched_once_and_falls_back(monkeypatch, answer, want):
    monkeypatch.setattr(fx, "_rate", None)
    calls = []

    class Sess:
        def get(self, *a, **k):
            calls.append(1)
            if answer is None:
                raise OSError("down")
            return Resp(answer)
    assert fx.gbp_usd(Sess()) == want
    assert fx.gbp_usd(Sess()) == want
    assert len(calls) == 1


# ---------- profit ----------
def test_uk_profit_uses_uk_postage_in_and_us_shipping_out():
    l = ebay.parse_item(gb_item(), "ebay_uk", RATE)
    sc = score.score_listing(l, JACKET, 200.0, {})
    assert sc.est_profit == pytest.approx(200 - 63.5 - 3.81 - 12 - 26)     # sell-side: US outerwear $12, 13% fee


def test_uk_postage_not_stated_uses_the_uk_estimate():
    l = ebay.parse_item(gb_item(shippingOptions=[]), "ebay_uk", RATE)
    assert score.buy_shipping_estimate(l, "outerwear") == pytest.approx(7 * RATE)
    assert score.buy_shipping_estimate(L(), "outerwear", {"outerwear": 14}) == 14
    assert score.score_listing(l, JACKET, 200.0, {}).est_profit == pytest.approx(200 - 63.5 - 8.89 - 12 - 26)


# ---------- comps stay on eBay US ----------
def test_uk_listing_never_lends_its_category_to_us_comps():
    l = ebay.parse_item(gb_item(), "ebay_uk", RATE)
    assert comps.leaf_of(l) is None
    assert comps.kind_of(comps.leaf_name_of(l)) == "outerwear"


def test_uk_title_is_put_in_us_words_for_comps():
    uk = L(site="ebay_uk", title="Jaeger Wool Jumper and Trousers")
    assert comps.us_title(uk) == "Jaeger Wool sweater and pants"
    assert comps.us_title(L(title="Jaeger Jumper")) == "Jaeger Jumper"


# ---------- who gets it ----------
def test_only_uk_buyers_scan_ebay_uk():
    assert not run.wants_site("ebay_uk", {}) and not run.wants_site("ebay_uk", {"uk_buying": False})
    assert run.wants_site("ebay_uk", {"uk_buying": True})
    assert run.wants_site("ebay", {}) and run.wants_site("poshmark", {})


def test_run_keeps_the_marketplaces_apart(monkeypatch):
    """Two users, one search each: only the UK buyer's search goes to eBay UK, and its deal is stored as ebay_uk."""
    us = Search(id="a", user_id="us", label="us", brand="Barbour", keywords="wax jacket", category="outerwear", max_price=127)
    uk = Search(id="b", user_id="uk", label="uk", brand="Barbour", keywords="wax jacket", category="outerwear", max_price=127)
    fetched, seen, reported = [], [], []

    def fake_fetch(sess, search, site="ebay", rate=1.0):
        fetched.append((search.id, site, rate))
        return [ebay.parse_item(gb_item(), "ebay_uk", rate)] if site == "ebay_uk" else []
    monkeypatch.setenv("EBAY_CLIENT_ID", "x")
    monkeypatch.setenv("EBAY_CLIENT_SECRET", "x")
    monkeypatch.setattr(DB, "searches", lambda self, only=None: [us, uk])
    monkeypatch.setattr(DB, "settings", lambda self: {"us": {}, "uk": {"uk_buying": True}})
    monkeypatch.setattr(DB, "seen", lambda self, user, site, ids: seen.append((user, site)) or {})
    monkeypatch.setattr(DB, "rejected", lambda self, *a: {})
    monkeypatch.setattr(run.ebay, "fetch", fake_fetch)
    monkeypatch.setattr(run.fx, "gbp_usd", lambda sess: RATE)
    monkeypatch.setattr(run, "get_comp", lambda *a: comps.SearchComp(median=250, n=50, p25=200, p75=300))
    monkeypatch.setattr(run, "refine_with_item_comps", lambda sess, c, *a, **k: c)
    monkeypatch.setattr(run, "print_report", lambda c, *a: reported.extend(c))
    monkeypatch.setattr("sys.argv", ["run"])
    assert run.main(["--dry-run", "--no-ai", "--site", "ebay", "--site", "ebay_uk"]) == 0
    assert [f for f in fetched if f[1] == "ebay_uk"] == [("b", "ebay_uk", RATE)]
    assert seen == [("uk", "ebay_uk")]
    assert [(c.search.user_id, c.listing.site) for c in reported] == [("uk", "ebay_uk")]


def test_item_comp_slots_are_shared_between_users():
    def cand(user, deal):
        s = Search(id=user, user_id=user, label=user, brand="b")
        sc = score.score_listing(L(), s, None, {})
        sc.deal_score = deal
        return run.Candidate(s, L(), sc)
    got = run.fair_order([cand("a", 90), cand("a", 89), cand("a", 88), cand("b", 50)])
    assert [(c.search.user_id, c.score.deal_score) for c in got] == [("a", 90), ("b", 50), ("a", 89), ("a", 88)]


# ---------- alerts ----------
def test_alert_shows_pounds_and_dollars():
    head, _ = push.format_alert("Barbour Bedale", 57.3, 60, "ebay_uk", "", gbp=45.0)
    assert head == "£45 (≈ $57) on eBay UK · ~$60 profit"
    assert push.format_alert("x", 57.3, None, "ebay", "")[0] == "$57 on eBay"


# ---------- filters for the designer searches ----------
@pytest.mark.parametrize("brand,title,ok", [
    ("Loewe", "Quince Black Pebbled Leather Shoulder Bag", False),
    ("Fendi", "MARC Black Embossed Croc Leather Shoulder Bag", False),
    ("Loewe", "LOEWE Anagram Tote Bag", True),
    ("Chloe", "Chloé Paraty Shoulder Bag", True),
    ("Saint Laurent", "YSL Kate Clutch Bag", True),
    ("Pringle of Scotland", "Pringle cashmere jumper", True),
    ("Carhartt", "Carheart Detroit Jacket", True),           # misspelled: the finds we want
])
def test_ebay_listing_must_name_the_brand(brand, title, ok):
    assert filters.names_brand(L(title=title), brand) is ok
    assert filters.names_brand(L(title=title, site="ebay_uk"), brand) is ok


def test_brand_may_be_in_the_description_and_poshmark_has_its_own_field():
    assert filters.names_brand(L(title="Nice tote", description="By Loewe, 2015"), "Loewe")
    assert filters.names_brand(L(title="Nice tote", site="poshmark"), "Loewe")


BAGS = Search(id="s", user_id="u", label="b", brand="Miu Miu", keywords="bag", category="accessories", max_price=300)


@pytest.mark.parametrize("title,out", [
    ("Miu Miu Dust Bag", True), ("Miu Miu pink Duster bag 8.5x13 with Logo", True),
    ("Miu Miu Parfums Round Straw Pouch", True), ("Miu Miu Light Blue Beauty Pouch", True),
    ("Miu Miu Garment Clothes Bag Cotton", True), ("Miu Miu Folding Sunglasses Case Black", True),
    ("Miu Miu Navy Wash Bag / Toiletry", True), ("Miu Miu Beauté Beige Knit Clutch", True), ("Miu Miu Make-Up Case Bag", True),
    ("Miu Miu Bear bag charm", True), ("Miu Miu Letter P Purse Bag Charm Keyring", True), ("Spare rivet for Miu Miu Bag", True),
    ("Miu Miu Suede Slingback Pumps Eu38 Box Dust Bag", False), ("Miu Miu Shoulder Bag with Bag Charm", False), ("Miu Miu bag, a beauty!", False),
    ("Miu Miu Shoulder Bag Zip Closure Dust Bag", False), ("Miu Miu Leather Tote with dust bag", False),
    ("Miu Miu Sunglasses with sunglasses case", False), ("Miu Miu Cat Eye Sunglasses", False),
])
def test_packaging_sold_alone_is_dropped(title, out):
    assert bool(filters.excluded(BAGS, L(title=title))) is out


@pytest.mark.parametrize("brand,title", [("Celine", "Celine Dion Eyes Sunglasses"), ("Chloe", "Chloe & Lex Straw Tote"),
                                         ("Loro Piana", "Loro Picano Cashmere Sweater"), ("Mulberry", "Kate Spade Mulberry Street Bag")])
def test_other_labels_with_the_brands_name(brand, title):
    assert filters.lookalike(title, brand)


def test_uk_childrens_ages():
    assert filters.excluded(JACKET, L(title="Barbour Wax Jacket Age 7-8")) == "children's size"
