"""Comp price = median of active asking prices after IQR outlier removal, x active->sold factor."""
from __future__ import annotations

import re
import statistics
from dataclasses import dataclass, field

from job import config


def _quartiles(xs: list[float]) -> tuple[float, float]:
    q = statistics.quantiles(xs, n=4, method="inclusive")
    return q[0], q[2]


def trim_outliers(prices: list[float], k: float = config.COMP_IQR_K) -> list[float]:
    xs = sorted(p for p in prices if p and p > 0)
    if len(xs) < 4:
        return xs
    q1, q3 = _quartiles(xs)
    iqr = q3 - q1
    lo, hi = q1 - k * iqr, q3 + k * iqr
    return [p for p in xs if lo <= p <= hi]


def median_active(prices: list[float]) -> tuple[float | None, int]:
    """(median asking price after trimming, sample size). None if too few comps."""
    kept = trim_outliers(prices)
    if len(kept) < config.COMP_MIN_SAMPLE:
        return None, len(kept)
    return round(statistics.median(kept), 2), len(kept)


_WOMENS = re.compile(r"\b(?:women|woman|womens|womans|ladies|lady)(?:'s|s')?(?![a-z])")
_MENS = re.compile(r"\bmen(?:'s|s'|s)?(?![a-z])")  # \b keeps it out of "women"


def gender_of(title: str) -> str | None:
    """'women' / 'men' when the title says so (one or the other), else None."""
    t = title.lower().replace("\u2019", "'")
    w, m = bool(_WOMENS.search(t)), bool(_MENS.search(t))
    return "women" if w and not m else "men" if m and not w else None


def condition_of(listing) -> str | None:
    """'new' (with or without tags) / 'used' when the listing says, else None. 'New with imperfections' is neither."""
    c = str((listing.raw or {}).get("condition") or "").lower().strip()
    if listing.site == "poshmark":
        if c in ("nwt", "ret"):
            return "new"
        if c.startswith("u") or c in ("good", "fair", "like_new"):
            return "used"
    elif c:
        if "pre-owned" in c or c.startswith("used"):
            return "used"
        if c in ("new", "new with tags", "new without tags", "new with box", "new without box"):
            return "new"
        return None
    if re.search(r"\b(?:nwt|new with tags|brand new with tags)\b", listing.title.lower()):
        return "new"
    return None


def comp_price(median_active_price: float | None, factor: float | None = None) -> float | None:
    if median_active_price is None:
        return None
    return round(median_active_price * (factor or config.COMP_ACTIVE_TO_SOLD), 2)


def spread(prices: list[float]) -> tuple[float | None, float | None, float | None, int]:
    """(25th percentile, median, 75th percentile, n) of asking prices after trimming; Nones if too few comps."""
    kept = trim_outliers(prices)
    if len(kept) < config.COMP_MIN_SAMPLE:
        return None, None, None, len(kept)
    q1, q3 = _quartiles(kept)
    return round(q1, 2), round(statistics.median(kept), 2), round(q3, 2), len(kept)


@dataclass
class SearchComp:
    """A search's comps: asking-price spread on eBay (or Poshmark), what kinds of item they are, which eBay Brand
    values are this brand, and the active->sold factor for this search."""
    median: float | None = None
    n: int = 0
    p25: float | None = None
    p75: float | None = None
    factor: float = config.COMP_ACTIVE_TO_SOLD
    categories: dict = field(default_factory=dict)   # eBay leaf id -> {"name", "n"}
    brands: list = field(default_factory=list)
    source: str = "ebay"

    @property
    def price(self) -> float | None:
        return comp_price(self.median, self.factor)

    @property
    def low(self) -> float | None:
        return comp_price(self.p25, self.factor)

    @property
    def high(self) -> float | None:
        return comp_price(self.p75, self.factor)


def leaf_of(listing) -> str | None:
    """The eBay leaf category id of an eBay US listing (its first category), else None. Comps come from eBay US, so a
    UK listing's category id is no use there."""
    if listing.site != "ebay":
        return None
    cats = (listing.raw or {}).get("categories") or []
    return str(cats[0].get("categoryId")) if cats and cats[0].get("categoryId") else None


# Kinds of item, from eBay's category names. Men's and women's categories have different ids but the same kind
# ("Sweaters"), and a search legitimately spans several categories of one kind. First match wins.
ITEM_KINDS = (
    ("belts", r"\bbelt"),
    ("ties", r"\bties\b|\bbow ties?\b|necktie"),
    ("bags", r"\bbags?\b|handbag|backpack|wallet|purse|tote|luggage|briefcase"),
    ("hats", r"\bhats?\b|\bcaps?\b|beanie"),
    ("scarves", r"scar(?:f|ves)|\bwraps\b|gloves|mittens"),
    ("jewellery", r"jewel|watch|sunglass|eyewear|cufflink|key ?chain|\bpins?\b"),
    ("shoes", r"shoe|boot|sneaker|heels?\b|sandal|\bflats\b|loafer|slipper|mules|clogs|oxfords"),
    ("swim", r"swim"),
    ("outerwear", r"coat|jacket|vest|blazer|parka|\bsuits?\b"),
    ("bottoms", r"jean|pant|shorts|skirt|legging|trouser|overall|jogger"),
    ("tops", r"shirt|\btops?\b|polo|sweater|jumper|hood|sweatshirt|blouse|tank|cardigan|jersey|\btees?\b"),
    ("dresses", r"dress"),
)


def kind_of(category_name: str | None) -> str | None:
    n = (category_name or "").lower()
    return next((k for k, pat in ITEM_KINDS if re.search(pat, n)), None) if n else None


def leaf_name_of(listing) -> str | None:
    if listing.site not in ("ebay", "ebay_uk"):
        return None
    cats = (listing.raw or {}).get("categories") or []
    return cats[0].get("categoryName") if cats else None


def kind_share(categories: dict, kind: str | None) -> float | None:
    """Share of the search's comps that are this kind of item; None when there are too few comps of a known kind."""
    counts: dict[str, int] = {}
    for v in (categories or {}).values():
        k = kind_of(v.get("name"))
        if k:
            counts[k] = counts.get(k, 0) + int(v.get("n") or 0)
    total = sum(counts.values())
    if kind is None or total < config.CATEGORY_MIN_SAMPLE:
        return None
    return counts.get(kind, 0) / total


def off_category(listing, categories: dict) -> bool:
    """A different kind of item from what this search's comps are (a tie in a belt search, shorts in a tops search):
    the search-wide price doesn't apply to it, so it has to be priced against its own kind or not at all."""
    share = kind_share(categories, kind_of(leaf_name_of(listing)))
    return share is not None and share < config.CATEGORY_MIN_SHARE


def common_leafs(categories: dict) -> set[str] | None:
    """The eBay leaf categories of the kinds of item this search's comps really are (None when too few to say)."""
    if kind_share(categories, "tops") is None:   # too few comps of any known kind
        return None
    return {leaf for leaf, v in categories.items()
            if (kind_share(categories, kind_of(v.get("name"))) or 0) >= config.CATEGORY_MIN_SHARE}


def calibrated_factor(all_asks: list[float], sold_asks: list[float]) -> tuple[float, int]:
    """(active->sold factor, sold sample) from watched comps: what the ones that sold asked, against what all of them
    asked, less a little for accepted offers, pulled toward the 0.85 default while few have sold."""
    kept = trim_outliers(all_asks)
    if not kept:
        return config.COMP_ACTIVE_TO_SOLD, 0
    lo, hi = kept[0], kept[-1]
    sold = [p for p in sold_asks if lo <= p <= hi]
    n = len(sold)
    if n < config.CALIBRATION_MIN_SOLD:
        return config.COMP_ACTIVE_TO_SOLD, n
    raw = statistics.median(sold) / statistics.median(kept) * config.CALIBRATION_OFFER_HAIRCUT
    k = config.CALIBRATION_PRIOR_N
    f = (n * raw + k * config.COMP_ACTIVE_TO_SOLD) / (n + k)
    lo_b, hi_b = config.CALIBRATION_BOUNDS
    return round(min(hi_b, max(lo_b, f)), 3), n


def us_title(listing) -> str:
    """The title in US sellers' words, for finding US comps: a UK "jumper" is a sweater there."""
    if listing.site != "ebay_uk":
        return listing.title
    return re.sub(r"[A-Za-z]+", lambda m: config.UK_TO_US_WORDS.get(m[0].lower(), m[0]), listing.title)


_NOISE = set("""
size sz mens men's men womens women's women ladies unisex nwt nwot euc guc vguc new with tags tag without the and
for a an in of on excellent condition great good gently used pre owned preowned rare authentic genuine free
shipping ship fast bundle look see photos pics read description nice cute xs s m l xl xxl xxxl 2xl 3xl 4xl
small medium large xlarge x-large xx-large petite tall regular fit euc! men’s women’s
""".split())
# Sizes and measurements; 3+ digit numbers are kept because they're often the model (501, 700-fill).
_SIZEISH = re.compile(r"^(?:\d{1,2}(?:x\d{1,2})?|w\d{2}|l\d{2}|\d{2}[wl]|(?:us|uk|eu)\d+|\d{1,2}\.\d|\d?x?l?t)$")


def item_query(title: str, brand: str, max_words: int = config.ITEM_COMP_MAX_WORDS) -> str:
    """Turn a listing title into an eBay query for the same item: brand + the words that identify the model,
    without sizes, condition talk and filler. 'Carhartt J97 Duck Detroit Jacket Mens XL EUC' ->
    'carhartt j97 duck detroit jacket'."""
    b = brand.lower().strip()
    text = re.sub(r"[^\w\s'&-]", " ", title.lower().replace("\u2019", "'").replace("\u200e", ""))
    if b:
        text = text.replace(b, " ")
    words: list[str] = []
    for w in text.split():
        w = w.strip("-'&")
        if not w or w in _NOISE or _SIZEISH.match(w) or len(w) < 2 or w in words:
            continue
        words.append(w)
        if len(words) >= max_words:
            break
    return " ".join(([b] if b else []) + words)


# Words that describe rather than identify: a "full zip" or a "black" one isn't a different item.
_DESCRIPTIVE = set("""
black white blue navy green red grey gray brown tan khaki olive beige cream pink purple yellow orange teal sage
burgundy maroon charcoal multicolor multi camo heather dark light zip full half quarter neck crew mock button up
outdoor outdoors hiking trim logo embroidered classic lightweight warm cozy soft oversized fit sleeve long short
hooded jacket's coat's color colour solid striped stripe plaid check print mens' womens' style made usa vintage
leather suede canvas denim wool merino cashmere silk cotton linen corduroy cord fleece nylon polyester sherpa
down quilted waxed wax lined insulated padded puffer flannel twill knit knitted cable buckle buttons brass gold
silver hardware y2k 70s 80s 90s 00s 2000s retro new nwt nwot tags euc guc rare authentic genuine men women unisex
small medium large xl xxl duck jacket shirt tee t-shirt pullover sweater jumper hoodie hoody vest coat pants jeans shorts belt
""".split())


def sibling_comp(listing, peers: list, search, search_median: float | None = None,
                 min_n: int = config.SIBLING_MIN_SAMPLE) -> tuple[float, int, str] | None:
    """Price a listing against the other listings in the same search results that share its most specific
    model word ("synchilla", "snap-t", "kyanite"), when at least min_n of them do. Materials, colours, eras and
    garment words ("leather", "canvas", "y2k", "jacket") don't count: on 2026-12-17 they priced a $35 belt at $149. No extra requests: the peers
    are the search's own results. Raising the price above the search-wide median takes a bigger sample than
    lowering it: a false alert costs more than a missed one. Returns (median asking, sample size, word) or None."""
    skip = set(search.query.lower().split()) | _DESCRIPTIVE
    words = [w for w in item_query(listing.title, search.brand, 12).split()[1 if search.brand else 0:] if w not in skip]
    best: tuple[float, int, str] | None = None
    for w in dict.fromkeys(words):
        pat = re.compile(rf"(?<![a-z0-9]){re.escape(w)}(?![a-z0-9])")
        prices = [p.price for p in peers if p.site_listing_id != listing.site_listing_id and pat.search(p.title.lower())]
        median, n = median_active(prices)
        if median is None or n < min_n:
            continue
        if search_median is not None and median > search_median:
            if n < config.SIBLING_MIN_RAISE:
                continue
            # Asking prices run high at the top end; a model word can lift the price, but only so far.
            median = min(median, round(search_median * config.SIBLING_MAX_RAISE, 2))
        if best is None or n < best[1] or (n == best[1] and median < best[0]):
            best = (median, n, w)
    return best
