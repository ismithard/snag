from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class Search:
    id: str
    user_id: str
    label: str
    brand: str
    keywords: str = ""
    exclude_keywords: str = ""
    size: str = ""
    category: str = "tops"
    max_price: float = 50.0
    min_profit: float = 10.0
    active: bool = True

    @classmethod
    def from_row(cls, r: dict[str, Any]) -> "Search":
        return cls(
            id=r["id"], user_id=r["user_id"], label=r["label"], brand=r["brand"],
            keywords=r.get("keywords") or "", exclude_keywords=r.get("exclude_keywords") or "",
            size=r.get("size") or "", category=r.get("category") or "tops",
            max_price=float(r["max_price"]), min_profit=float(r.get("min_profit") or 10),
            active=r.get("active", True),
        )

    @property
    def is_clothing(self) -> bool:
        """False for 'other' searches (phone cases, homeware...): clothing-only rules and eBay's clothing
        category don't apply to them."""
        return self.category != "other"

    @property
    def query(self) -> str:
        return " ".join(p for p in (self.brand, self.keywords) if p).strip()

    @property
    def sizes(self) -> list[str]:
        """'M, L / XL' -> ['M', 'L', 'XL']: a search can take several sizes."""
        import re
        return [x.strip() for x in re.split(r",|\s/\s|\s+or\s+", self.size) if x.strip()]

    @property
    def excludes(self) -> list[str]:
        return [w.strip().lower() for w in self.exclude_keywords.split(",") if w.strip()]


@dataclass
class Listing:
    site: str
    site_listing_id: str
    title: str
    price: float
    url: str
    description: str = ""
    shipping_cost: float | None = None
    image_urls: list[str] = field(default_factory=list)
    size: str | None = None
    seller_name: str | None = None
    seller_rating: float | None = None       # 0-5 stars, or eBay feedback % (see rating_scale)
    rating_scale: str = "5star"              # "5star" | "pct"
    seller_sales_count: int | None = None
    listed_at: datetime | None = None
    accepts_offers: bool = False
    # Listings priced in another currency (eBay UK): `price` and `shipping_cost` are in USD at `fx_rate`.
    orig_price: float | None = None
    orig_currency: str | None = None
    fx_rate: float = 1.0
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class Score:
    comp_price: float | None
    est_resale: float | None
    est_profit: float | None
    discount_pct: float | None
    signal_score: int
    signals: list[str]
    deal_score: int
    ai_score: int | None = None
    ai_reason: str | None = None
    ai: dict[str, Any] | None = None
    comp_basis: str = "search"     # "listing" when priced from eBay matches for this listing's own title
    comp_n: int | None = None
    comp_word: str | None = None   # with comp_basis "similar": the model word shared with the peers it was priced on
    comp_low: float | None = None  # resale at the low end of the comps (25th percentile asking x the sold factor)
    comp_high: float | None = None
    comp_factor: float | None = None   # the active->sold factor used (0.85 until this search has sold data)
    profit_low: float | None = None    # profit if it resells at comp_low


class SiteBlocked(Exception):
    """The site answered 403/429/challenge: stop hitting it for a while."""
