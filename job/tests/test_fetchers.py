from datetime import timezone

from job.fetchers import depop, ebay, poshmark
from job.models import Search

S = Search(id="s1", user_id="u", label="Carhartt", brand="Carhartt", keywords="jacket", max_price=60, category="outerwear")


def test_ebay_parse(ebay_json):
    items = [ebay.parse_item(i) for i in ebay_json["itemSummaries"]]
    a, b, c, gbp = items
    assert gbp is None  # non-USD dropped
    assert a.price == 38.0 and a.shipping_cost == 9.95
    assert a.seller_name is None  # never stored for eBay
    assert a.seller_rating == 96.1 and a.rating_scale == "pct" and a.seller_sales_count == 4
    assert a.accepts_offers is True
    assert len(a.image_urls) == 2
    assert a.listed_at.tzinfo == timezone.utc
    assert b.shipping_cost is None  # calculated shipping = unknown
    assert c.image_urls == []


def test_ebay_query_includes_misspellings():
    q = ebay.build_query(S)
    assert q.startswith("(Carhartt, carhart") and q.endswith("jacket")
    assert ebay.build_query(Search(id="x", user_id="u", label="n", brand="Nike", keywords="vintage")) == "Nike vintage"


def test_ebay_fetch_uses_api(monkeypatch, ebay_json):
    calls = {}

    def fake(sess, params, site="ebay"):
        calls.update(params)
        return ebay_json

    monkeypatch.setattr(ebay, "_api_get", fake)
    out = ebay.fetch(None, S)
    assert len(out) == 3
    assert "price:[..60.00]" in calls["filter"] and calls["sort"] == "newlyListed"


def test_poshmark_parse(posh_json):
    items = [poshmark.parse_item(i) for i in posh_json["data"]]
    items = [i for i in items if i]
    assert len(items) > 40
    l = items[0]
    assert l.site == "poshmark" and l.url.startswith("https://poshmark.com/listing/")
    assert l.price > 0 and l.shipping_cost == 8.27
    assert l.image_urls and l.image_urls[0].startswith("https://")
    assert l.size
    assert l.listed_at is not None


def test_poshmark_fetch_caps_price(monkeypatch, posh_json):
    monkeypatch.setattr(poshmark, "fetch_raw", lambda sess, s: posh_json["data"])
    s = Search(id="s", user_id="u", label="p", brand="Patagonia", keywords="fleece", max_price=35)
    under, peers = poshmark.fetch(None, s)
    assert all(l.price <= 35 for l in under)
    assert len(peers) >= len(under) and any(l.price > 35 for l in peers)


def test_depop_off_by_default(monkeypatch):
    monkeypatch.delenv("DEPOP_ENABLED", raising=False)
    assert depop.enabled() is False
    assert "depop.com/search/?q=Carhartt+jacket" in depop.search_url(S)


def test_ebay_comps_skip_kids_and_bundles(monkeypatch):
    items = [
        {"itemId": "1", "title": "Carhartt Detroit jacket mens L", "price": {"value": "120.00"}},
        {"itemId": "2", "title": "Carhartt jacket boys size 8", "price": {"value": "25.00"}},
        {"itemId": "3", "title": "Lot of 3 Carhartt jackets", "price": {"value": "200.00"}},
        {"itemId": "4", "title": "Carhartt chore coat", "price": {"value": "90.00"}},
    ]
    monkeypatch.setattr(ebay, "_api_get", lambda sess, params: {"itemSummaries": items})
    s = Search(id="s", user_id="u", label="c", brand="Carhartt", keywords="jacket", max_price=60)
    assert ebay.fetch_comp_prices(None, s) == [120.0, 90.0]
