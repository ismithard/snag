"""Poshmark via the JSON endpoint its own search page calls (/vm-rest/posts, not robots-disallowed)."""
from __future__ import annotations

import json
import logging
from datetime import datetime

import requests

from job import config, http
from job.models import Listing, Search

log = logging.getLogger("snag.poshmark")
URL = "https://poshmark.com/vm-rest/posts"


def _parse_dt(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s)
    except ValueError:
        return None


def parse_item(it: dict) -> Listing | None:
    try:
        price = float(it.get("price") if it.get("price") is not None else it["price_amount"]["val"])
    except (KeyError, TypeError, ValueError):
        return None
    if (it.get("price_amount") or {}).get("currency_code", "USD") != "USD":
        return None
    if (it.get("inventory") or {}).get("status", "available") != "available":
        return None
    pics = [p.get("url_large") or p.get("url") for p in it.get("pictures") or [] if p.get("url") or p.get("url_large")]
    cover = (it.get("cover_shot") or {}).get("url_large") or it.get("picture_url")
    images = ([cover] if cover else []) + [p for p in pics if p != cover]
    shipping = 0.0 if it.get("shipping_discount_type") == "free" else config.POSHMARK_FLAT_SHIPPING
    raw = {k: it.get(k) for k in ("id", "brand", "category", "department", "category_v2", "like_count", "original_price",
                                     "condition")}
    return Listing(
        site="poshmark",
        site_listing_id=it["id"],
        title=it.get("title", ""),
        description=it.get("description") or "",
        price=price,
        shipping_cost=shipping,
        url=f"https://poshmark.com/listing/{it['id']}",
        image_urls=images,
        size=(it.get("size_obj") or {}).get("display") or it.get("size"),
        seller_name=it.get("creator_username"),
        seller_rating=None,          # not in search results
        seller_sales_count=None,
        listed_at=_parse_dt(it.get("first_published_at") or it.get("created_at")),
        accepts_offers=False,        # every Posh listing takes offers; only explicit "OBO" text counts
        raw=raw,
    )


def fetch_raw(sess: requests.Session, search: Search) -> list[dict]:
    req = {
        "filters": {"department": "All", "inventory_status": ["available"]},
        "query": search.query,
        "sort_by": "added_desc",
        "count": config.RESULTS_PER_QUERY,
    }
    resp = http.get(sess, "poshmark", URL, params={"request": json.dumps(req), "summarize": "true"})
    data = resp.json()
    if data.get("error"):
        raise RuntimeError(f"poshmark error: {data['error']}")
    return data.get("data") or []


def fetch(sess: requests.Session, search: Search) -> tuple[list[Listing], list[Listing]]:
    """Returns (listings under max_price, every comparable listing seen at any price). The second list is the
    comp fallback and the pool for pricing a listing against its closest siblings."""
    items = [l for l in (parse_item(it) for it in fetch_raw(sess, search)) if l]
    log.info("poshmark %r: %d listings", search.label, len(items))
    from job.scoring.filters import excluded  # comps should ignore kids' sizes, bundles, fakes, search excludes
    peers = [l for l in items if not excluded(search, l)]
    return [l for l in items if l.price <= search.max_price], peers
