"""Seller signals that hint the item is underpriced or the seller is motivated."""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timezone

from rapidfuzz import fuzz

from job import config
from job.models import Listing


def _fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9 ]+", "", s.lower().replace("'", ""))


def brand_in(text: str, brand: str) -> bool:
    return _fold(brand).replace(" ", "") in _fold(text).replace(" ", "")


def misspelled_brand(title: str, brand: str) -> bool:
    """Title contains something close to, but not exactly, the brand (e.g. 'Ralph Loren')."""
    if brand_in(title, brand):
        return False
    b = _fold(brand)
    words = _fold(title).split()
    n = max(1, len(b.split()))
    for size in {n, n + 1, max(1, n - 1)}:
        for i in range(len(words) - size + 1):
            chunk = " ".join(words[i:i + size])
            if abs(len(chunk) - len(b)) > 3:
                continue
            if fuzz.ratio(chunk, b) >= config.FUZZY_BRAND_MIN:
                return True
    return False


def compute(listing: Listing, brand: str, now: datetime | None = None) -> tuple[int, list[str]]:
    now = now or datetime.now(timezone.utc)
    hits: list[str] = []
    text = f"{listing.title}\n{listing.description}".lower()

    if misspelled_brand(listing.title, brand):
        hits.append("misspelled_brand")
    elif not brand_in(listing.title, brand) and brand_in(listing.description, brand):
        hits.append("brand_only_in_description")

    if 0 < len(listing.image_urls) <= config.FEW_PHOTOS_MAX:
        hits.append("few_photos")

    low = False
    if listing.seller_rating is not None:
        limit = config.LOW_RATING_EBAY_PCT if listing.rating_scale == "pct" else config.LOW_RATING_5STAR
        low = listing.seller_rating < limit
    if listing.seller_sales_count is not None and listing.seller_sales_count < config.FEW_SALES:
        low = True
    if low:
        hits.append("new_or_low_rated_seller")

    if any(re.search(rf"\b{re.escape(p)}\b", text) for p in config.OFFER_PHRASES):
        hits.append("open_to_offers")
    elif listing.accepts_offers:
        hits.append("best_offer")  # worth an offer, but no points: nearly every eBay listing has it

    if listing.listed_at:
        listed = listing.listed_at if listing.listed_at.tzinfo else listing.listed_at.replace(tzinfo=timezone.utc)
        if (now - listed).days > config.STALE_DAYS:
            hits.append("stale_listing")

    score = min(100, sum(config.SIGNAL_POINTS[h] for h in hits))
    return score, hits
