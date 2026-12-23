"""Depop.

As of 2026-12 Depop answers 403 "Sorry, not authorized" to every non-browser client, including a
plain request for its search page and robots.txt (tested from a home Mac IP, see DECISIONS.md).
Getting past that would mean defeating their bot protection, which this project won't do.

So this fetcher is off by default (DEPOP_ENABLED=1 turns it on). When on, it makes one ordinary
request; a 403 trips the shared 6-hour backoff. If Depop ever opens a public endpoint again, fill
in parse_item and it slots straight into the pipeline. The PWA offers a one-tap "Search Depop"
link for each saved search meanwhile.
"""
from __future__ import annotations

import logging
import os
from urllib.parse import quote_plus

import requests

from job import http
from job.models import Listing, Search

log = logging.getLogger("snag.depop")
API = "https://webapi.depop.com/api/v2/search/products/"


def enabled() -> bool:
    return os.getenv("DEPOP_ENABLED") == "1"


def search_url(search: Search) -> str:
    return f"https://www.depop.com/search/?q={quote_plus(search.query)}&priceMax={int(search.max_price)}"


def parse_item(it: dict) -> Listing | None:
    try:
        price = float((it.get("price") or {}).get("priceAmount"))
    except (TypeError, ValueError):
        return None
    slug = it.get("slug") or ""
    pics = []
    for p in it.get("pictures") or it.get("preview", {}).values() or []:
        if isinstance(p, dict):
            pics.append(p.get("url") or next(iter(p.values()), None))
        elif isinstance(p, str):
            pics.append(p)
    return Listing(
        site="depop",
        site_listing_id=str(it.get("id") or slug),
        title=(it.get("description") or slug).split("\n")[0][:140],
        description=it.get("description") or "",
        price=price,
        shipping_cost=None,
        url=f"https://www.depop.com/products/{slug}/" if slug else "",
        image_urls=[p for p in pics if p],
        size=", ".join(it.get("sizes") or []) or None,
        raw={"id": it.get("id"), "slug": slug},
    )


def fetch(sess: requests.Session, search: Search) -> list[Listing]:
    params = {"what": search.query, "country": "us", "currency": "USD",
              "itemsPerPage": "24", "priceMax": str(int(search.max_price)), "sort": "newlyListed"}
    data = http.get(sess, "depop", API, params=params).json()
    out = [l for l in (parse_item(it) for it in data.get("products") or []) if l]
    log.info("depop %r: %d listings", search.label, len(out))
    return out
