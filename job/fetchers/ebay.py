"""eBay via the official Browse API (OAuth client-credentials)."""
from __future__ import annotations

import base64
import logging
import os
import re
import time
from dataclasses import dataclass
from datetime import datetime

import requests

from job import config, http
from job.models import Listing, Search

log = logging.getLogger("snag.ebay")
TOKEN_URL = "https://api.ebay.com/identity/v1/oauth2/token"
SEARCH_URL = "https://api.ebay.com/buy/browse/v1/item_summary/search"
CLOTHING_CATEGORY = "11450"  # Clothing, Shoes & Accessories
_token: tuple[str, float] | None = None

# site -> (marketplace header, seller country, currency). eBay UK is its own marketplace: asking EBAY_US for GB
# sellers only finds the few that ship abroad (78 against 3,315 for "Jaeger camel coat").
MARKETS = {"ebay": ("EBAY_US", "US", "USD"), "ebay_uk": ("EBAY_GB", "GB", "GBP")}


def configured() -> bool:
    return bool(os.getenv("EBAY_CLIENT_ID") and os.getenv("EBAY_CLIENT_SECRET"))


def _get_token(sess: requests.Session) -> str:
    global _token
    if _token and _token[1] > time.time() + 60:
        return _token[0]
    creds = f"{os.environ['EBAY_CLIENT_ID']}:{os.environ['EBAY_CLIENT_SECRET']}".encode()
    r = sess.post(
        TOKEN_URL,
        headers={
            "Authorization": "Basic " + base64.b64encode(creds).decode(),
            "Content-Type": "application/x-www-form-urlencoded",
        },
        data={"grant_type": "client_credentials", "scope": "https://api.ebay.com/oauth/api_scope"},
        timeout=config.REQUEST_TIMEOUT,
    )
    r.raise_for_status()
    body = r.json()
    _token = (body["access_token"], time.time() + int(body.get("expires_in", 7200)))
    return _token[0]


_scopes: dict[str, dict] = {}


def _fold(s: str) -> str:
    import unicodedata
    return re.sub(r"[^a-z0-9]+", "", unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower())


def _scope(sess: requests.Session, search: Search, site: str = "ebay") -> dict:
    """Where to look on eBay. Clothing searches stay in Clothing, Shoes & Accessories. Anything else (phone cases...)
    goes to the category eBay itself picks for the query, held to the Brand values that are this brand: across all of
    eBay, 'wildflower' also matches every floral case. Looked up once per run per search (one small request)."""
    if search.is_clothing:
        return {"category_ids": CLOTHING_CATEGORY}
    _, country, currency = MARKETS[site]
    key = f"{site}:{search.query.lower()}"
    if key not in _scopes:
        scope: dict = {}
        try:
            d = _api_get(sess, {"q": search.query, "limit": "1", "fieldgroups": "ASPECT_REFINEMENTS",
                                "filter": f"priceCurrency:{currency},itemLocationCountry:{country}"}, site)
            ref = d.get("refinement") or {}
            cat = ref.get("dominantCategoryId")
            if cat:
                scope["category_ids"] = str(cat)
                b = _fold(search.brand)
                values = [v.get("localizedAspectValue", "") for a in ref.get("aspectDistributions") or []
                          if a.get("localizedAspectName") == "Brand" for v in a.get("aspectValueDistributions") or []]
                mine = [v for v in values if b and _fold(v).startswith(b) and not re.search(r"[{}|]", v)]
                if mine:
                    scope["aspect_filter"] = f"categoryId:{cat},Brand:{{{'|'.join(mine)}}}"
        except Exception as e:  # noqa: BLE001 - fall back to a plain search
            log.warning("ebay scope lookup failed for %r: %s", search.label, e)
        _scopes[key] = scope
        log.info("ebay scope %r: %s", search.label, scope or "all of eBay")
    return _scopes[key]


def build_query(search: Search, include_misspellings: bool = True, site: str = "ebay") -> str:
    brand = search.brand.strip()
    variants = [brand]
    if include_misspellings:
        variants += config.BRAND_MISSPELLINGS.get(brand.lower(), [])
    brand_part = f"({', '.join(variants)})" if len(variants) > 1 else brand
    keywords = search.keywords.strip()
    if site == "ebay_uk":
        keywords = " ".join(config.US_TO_UK_KEYWORDS.get(w.lower(), w) for w in keywords.split())
    return " ".join(p for p in (brand_part, keywords) if p)


def _api_get(sess: requests.Session, params: dict, site: str = "ebay") -> dict:
    headers = {
        "Authorization": f"Bearer {_get_token(sess)}",
        "X-EBAY-C-MARKETPLACE-ID": MARKETS[site][0],
        "Accept": "application/json",
    }
    # one API, one key: both marketplaces share the "ebay" spacing and backoff
    return http.get(sess, "ebay", SEARCH_URL, params=params, headers=headers).json()


def _parse_dt(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


def parse_item(it: dict, site: str = "ebay", rate: float = 1.0) -> Listing | None:
    """`rate` turns the marketplace's own currency into USD (1 for eBay US)."""
    currency = MARKETS[site][2]
    try:
        price = float(it["price"]["value"])
    except (KeyError, TypeError, ValueError):
        return None
    if it.get("price", {}).get("currency", "USD") != currency:
        return None
    shipping = None
    for opt in it.get("shippingOptions") or []:
        cost = opt.get("shippingCost") or {}
        if cost.get("value") is not None and cost.get("currency", currency) == currency:
            shipping = round(float(cost["value"]) * rate, 2)
            break
    images = []
    if (it.get("image") or {}).get("imageUrl"):
        images.append(it["image"]["imageUrl"])
    images += [a["imageUrl"] for a in it.get("additionalImages") or [] if a.get("imageUrl")]
    seller = it.get("seller") or {}
    rating = seller.get("feedbackPercentage")
    raw = {k: it.get(k) for k in ("itemId", "condition", "buyingOptions", "itemLocation", "categories", "shortDescription")}
    return Listing(
        site=site,
        site_listing_id=it["itemId"],
        title=it.get("title", ""),
        description=it.get("shortDescription") or "",
        price=round(price * rate, 2),
        shipping_cost=shipping,
        url=it.get("itemWebUrl") or it.get("itemAffiliateWebUrl") or "",
        image_urls=images,
        size=None,
        seller_name=None,  # deliberately not stored (eBay account-deletion exemption)
        seller_rating=float(rating) if rating not in (None, "") else None,
        rating_scale="pct",
        seller_sales_count=seller.get("feedbackScore"),
        listed_at=_parse_dt(it.get("itemCreationDate")),
        accepts_offers="BEST_OFFER" in (it.get("buyingOptions") or []),
        orig_price=price if currency != "USD" else None,
        orig_currency=currency if currency != "USD" else None,
        fx_rate=rate,
        raw=raw,
    )


def fetch(sess: requests.Session, search: Search, site: str = "ebay", rate: float = 1.0) -> list[Listing]:
    """Newest listings for a saved search, already capped at max_price (which is in USD, whatever the marketplace)."""
    _, country, currency = MARKETS[site]
    params = {
        "q": build_query(search, site=site),
        "sort": "newlyListed",
        "limit": str(config.RESULTS_PER_QUERY),
        "filter": f"price:[..{search.max_price / rate:.2f}],priceCurrency:{currency},"
                  f"buyingOptions:{{FIXED_PRICE|BEST_OFFER}},itemLocationCountry:{country}",
    }
    params.update(_scope(sess, search, site))
    data = _api_get(sess, params, site)
    out = [l for l in (parse_item(it, site, rate) for it in data.get("itemSummaries") or []) if l]
    log.info("%s %r: %d listings", site, search.label, len(out))
    return out


@dataclass
class CompItem:
    price: float
    item_id: str
    title: str
    leaf_id: str | None = None
    leaf_name: str | None = None


def matching_brands(values: list[str], brand: str) -> list[str]:
    """eBay Brand values that are this brand: "Polo Ralph Lauren", "Carhartt WIP", "Stüssy". Not the labels that only
    carry its name ("Paolo Gucci"), and none with characters that would break the filter."""
    b = _fold(brand)
    imposters = {_fold(x) for x in config.BRAND_IMPOSTERS.get(brand.lower().strip(), ())}
    return [v for v in values
            if b and b in _fold(v) and _fold(v) not in imposters and not re.search(r"[{}|,]", v)]


def brand_values(sess: requests.Session, search: Search) -> list[str]:
    """This brand's Brand values among eBay results for the search (one small request, at comp refresh)."""
    if not search.brand:
        return []
    d = _api_get(sess, {"q": search.query, "limit": "1", "fieldgroups": "ASPECT_REFINEMENTS",
                        "filter": "priceCurrency:USD,itemLocationCountry:US", **_scope(sess, search)})
    values = [v.get("localizedAspectValue", "") for a in (d.get("refinement") or {}).get("aspectDistributions") or []
              if a.get("localizedAspectName") == "Brand" for v in a.get("aspectValueDistributions") or []]
    return matching_brands(values, search.brand)


def _leaf(it: dict) -> tuple[str | None, str | None]:
    ids = it.get("leafCategoryIds") or []
    cats = it.get("categories") or []
    leaf = str(ids[0]) if ids else (str(cats[0].get("categoryId")) if cats else None)
    name = next((c.get("categoryName") for c in cats if str(c.get("categoryId")) == leaf), None)
    return leaf, name


def fetch_comp_items(sess: requests.Session, search: Search, query: str | None = None,
                     gender: str | None = None, condition: str | None = None, category: str | None = None,
                     brands: list[str] | None = None, leafs: set[str] | None = None) -> list[CompItem]:
    """Similar active Buy It Now listings (no price cap) for the comp median, with their eBay category.
    `query` overrides the search's own terms (used for one listing's title). `condition` ('new'/'used') asks eBay
    for that condition only; `gender` ('women'/'men') drops comps titled for the other one (eBay's Department
    filter does nothing at the top clothing category, so titles decide). `category` looks in one eBay category
    (the listing's own), `brands` keeps to eBay's Brand values for this brand (no "Paolo Gucci" in Gucci's comps),
    and `leafs` keeps comps in those categories only."""
    # a single wanted size narrows the comps; several sizes would just confuse the query
    one_size = search.sizes[0] if len(search.sizes) == 1 else ""
    q = query or " ".join(p for p in (search.brand, search.keywords, one_size) if p)
    params = {
        "q": q,
        "limit": str(config.COMP_SAMPLE_LIMIT),
        "filter": "buyingOptions:{FIXED_PRICE},priceCurrency:USD,itemLocationCountry:US"
                  + (f",conditions:{{{condition.upper()}}}" if condition in ("new", "used") else ""),
    }
    params.update(_scope(sess, search))
    if category and search.is_clothing:
        params["category_ids"] = category
    if brands and search.is_clothing and params.get("category_ids"):
        params["aspect_filter"] = f"categoryId:{params['category_ids']},Brand:{{{'|'.join(brands)}}}"
    data = _api_get(sess, params)
    from job.scoring.comps import gender_of
    from job.scoring.filters import excluded  # comps should ignore kids' sizes, bundles, fakes, search excludes
    out = []
    for it in data.get("itemSummaries") or []:
        try:
            price = float(it["price"]["value"])
        except (KeyError, TypeError, ValueError):
            continue
        probe = Listing(site="ebay", site_listing_id=str(it.get("itemId", "")), title=it.get("title") or "",
                        price=price, url="", image_urls=[])
        if gender and gender_of(probe.title) not in (gender, None):
            continue
        leaf, name = _leaf(it)
        if leafs is not None and leaf not in leafs:
            continue
        if not excluded(search, probe):
            out.append(CompItem(price, probe.site_listing_id, probe.title, leaf, name))
    return out


def fetch_comp_prices(sess: requests.Session, search: Search, query: str | None = None, **kw) -> list[float]:
    """Asking prices only (see fetch_comp_items)."""
    return [c.price for c in fetch_comp_items(sess, search, query, **kw)]


ITEM_URL = "https://api.ebay.com/buy/browse/v1/item/"


def item_status(sess: requests.Session, item_id: str) -> dict:
    """Has this listing sold? {"status": "sold"|"ended"|"active"|"gone", "price", "ended_at"}. eBay's getItem still
    answers for a while after a listing ends: an estimated sold quantity says it sold, an end date without one says
    the seller ended it. Not found at all: "gone" (can't tell which)."""
    headers = {"Authorization": f"Bearer {_get_token(sess)}", "X-EBAY-C-MARKETPLACE-ID": "EBAY_US",
               "Accept": "application/json"}
    try:
        it = http.get(sess, "ebay", ITEM_URL + requests.utils.quote(item_id, safe=""), headers=headers).json()
    except requests.HTTPError as e:
        if e.response is not None and e.response.status_code in (404, 410):
            return {"status": "gone", "price": None, "ended_at": None}
        raise
    return parse_status(it)


def parse_status(it: dict) -> dict:
    av = (it.get("estimatedAvailabilities") or [{}])[0]
    try:
        price = float((it.get("price") or {}).get("value"))
    except (TypeError, ValueError):
        price = None
    sold = int(av.get("estimatedSoldQuantity") or 0)
    ended = it.get("itemEndDate")
    if sold > 0:
        return {"status": "sold", "price": price, "ended_at": ended}
    end = _parse_dt(ended)
    if (end and end <= datetime.now(end.tzinfo)) or av.get("estimatedAvailabilityStatus") == "OUT_OF_STOCK":
        return {"status": "ended", "price": price, "ended_at": ended}
    return {"status": "active", "price": price, "ended_at": None}
