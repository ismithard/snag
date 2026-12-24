"""Hard filters applied before scoring: size, exclusions, price."""
from __future__ import annotations

import re

from job import config
from job.models import Listing, Search

_WORD = re.compile(r"[a-z0-9]+(?:[-/][a-z0-9]+)*")


def _canon_size(s: str) -> str | None:
    s = s.strip().lower().replace("size", "").strip()
    for canon, spellings in config.SIZE_SYNONYMS.items():
        if s in spellings:
            return canon
    return s.upper() or None


def size_in_text(wanted: str, text: str) -> bool | None:
    """True/False if the text clearly states a size, None if it states none we can read."""
    canon = _canon_size(wanted)
    t = text.lower()
    letter_sizes = {c: sp for c, sp in config.SIZE_SYNONYMS.items()}
    if canon in letter_sizes:
        found_any = False
        for c, spellings in letter_sizes.items():
            for sp in spellings:
                # single letters only count when flagged as a size ("size m", "sz l", "men's m")
                if len(sp) == 1:
                    pat = rf"\b(?:size|sz|men'?s|mens|women'?s|womens)\s*{sp}\b"
                else:
                    pat = rf"(?<![a-z0-9]){re.escape(sp)}(?![a-z0-9])"
                if re.search(pat, t):
                    if c == canon:
                        return True
                    found_any = True
        return False if found_any else None
    # numeric / waist sizes like 32, 32x30, 10.5. In "WxL" only the waist (first number) counts,
    # unless the search itself asks for a waist and length.
    w = wanted.strip().lower()
    pair = _WXL.fullmatch(w)
    if pair:
        if re.search(rf"(?<![0-9.]){pair[1]}\s*[x×]\s*{pair[2]}(?![0-9])", t):
            return True
        return False if re.search(r"(?<![0-9.])\d{2}\s*[x×]\s*\d{2}(?![0-9])", t) else None
    wxl = re.findall(r"(?<![0-9.])(\d{2})\s*[x×]\s*\d{2}(?![0-9])", t)
    if wxl:
        return w in wxl
    if re.search(rf"(?<![0-9.]){re.escape(w)}(?![0-9])", t):
        return True
    return None


_WXL = re.compile(r"(\d{2})\s*[x×]\s*(\d{2})")


def field_matches(wanted: str, field: str) -> bool:
    """A listing's explicit size field, e.g. 'M', 'M (8-10)', '32x30', 'US 10.5'."""
    f = field.strip().lower()
    pair = _WXL.fullmatch(wanted.strip().lower())
    if pair:  # search wants waist x length: the length must match too when the listing gives one
        got = _WXL.search(f)
        return (got[1], got[2]) == (pair[1], pair[2]) if got else pair[1] in re.findall(r"\d{2}", f)[:1]
    cw = _canon_size(wanted)
    m = re.match(r"\s*(\d+(?:\.\d+)?)\s*[x×/]\s*\d+", f)
    tokens = [m.group(1)] if m else [t for t in re.split(r"[\s,()/]+", f) if t] + [f]
    return any(_canon_size(t) == cw for t in tokens)


def size_matches(search: Search, listing: Listing) -> tuple[bool, bool]:
    """(passes, verified). Unknown size passes but is flagged as unverified. Any of the search's sizes will do."""
    sizes = search.sizes
    if not sizes:
        return True, True
    if listing.size:
        return any(field_matches(w, listing.size) for w in sizes), True
    text = f"{listing.title} {listing.description[:300]}"
    hits = [size_in_text(w, text) for w in sizes]
    if any(h is True for h in hits):
        return True, True
    if all(h is False for h in hits):
        return False, True
    return True, False


def lookalike(title: str, brand: str) -> bool:
    """'Carhartt Style Jacket', 'Old Navy ... Carhart Style', 'like Barbour': named after the brand, not made by it."""
    from job.scoring.signals import brand_in, misspelled_brand
    if not brand.strip():
        return False
    if any(p in title.lower() for p in config.BRAND_IMPOSTERS.get(brand.strip().lower(), ())):
        return True
    words = re.findall(r"[#\w'’.:]+", title.lower().replace("-", " "))
    n = max(1, len(brand.split()))

    def is_brand(chunk: list[str]) -> bool:
        s = " ".join(chunk)
        return bool(s) and (brand_in(s, brand) or misspelled_brand(s, brand))

    for i, w in enumerate(words):
        if w.strip(":") in config.LOOKALIKE_AFTER and i > 0:
            nxt = words[i + 1] if i + 1 < len(words) else ""
            if w.endswith(":") or nxt.startswith(("#", ":", "no.", "number")) or re.search(r"\d", nxt) or re.fullmatch(r"i{1,3}|iv|v", nxt):
                continue  # a style number
            if is_brand(words[max(0, i - n):i]) or is_brand(words[max(0, i - n - 1):i]):
                return True
    flat = " ".join(words)
    for lead in config.LOOKALIKE_BEFORE:
        for m in re.finditer(rf"(?<![\w']){re.escape(lead)}\s+", flat):
            if is_brand(flat[m.end():].split()[:n]) or is_brand(flat[m.end():].split()[:n + 1]):
                return True
    return False


_ZIP = r"zip[- ]?(?:in|out)"


def excluded(search: Search, listing: Listing) -> str | None:
    if lookalike(listing.title, search.brand):
        return "not the brand"
    text = f"{listing.title} {listing.description[:500]}".lower()
    clothing = search.is_clothing
    globals_ = [w for w in config.GLOBAL_EXCLUDES if clothing or w not in config.CLOTHING_ONLY_EXCLUDES]
    for w in globals_ + search.excludes:
        if re.search(rf"(?<![a-z0-9]){re.escape(w)}(?![a-z0-9])", text):
            return w
    title = listing.title.lower()
    for pat in config.BUNDLE_PATTERNS:
        if re.search(pat, title):
            return "multi-item listing"
    if not clothing:
        return _stemmed_other_item(search, text)
    for pat in config.NON_APPAREL_PATTERNS:
        if re.search(pat, title):
            return "not clothing"
    if packaging_only(title):
        return "packaging"
    if re.search(config.PART_WORDS, title) and not re.search(config.GARMENT_WORDS, title):
        return "a part, not the garment"
    # "Trench Coat Wool Liner" names the coat only to say what the liner fits; "coat with liner" is the coat.
    # "Lining" is a liner only when the title says it comes out ("inner lining", "lining zip in"): plain
    # "nova check lining" describes the coat it's inside.
    liner = re.search(r"\bliners?\b", title) or re.search(
        rf"\b(?:inner|{_ZIP}|removable|detachable|button[- ]?in)\s+linings?\b|\blinings?\s+(?:{_ZIP}|only)\b", title)
    if liner and not re.search(r"\b(?:with|includes?|including|plus|and)\b|\bw/|&", title[:liner.start()]):
        return "a part, not the garment"
    for pat in config.KIDS_PATTERNS:
        if re.search(pat, title):
            return "children's size"
    if listing.size and re.search(config.KIDS_SIZE_FIELD, listing.size.lower()):
        return "children's size"
    stem = _stemmed_other_item(search, text)
    if stem:
        return stem
    dep = (listing.raw or {}).get("department")
    if isinstance(dep, dict):
        dep = dep.get("display") or dep.get("slug")
    if isinstance(dep, str) and dep.strip().lower() in config.KIDS_DEPARTMENTS:
        return "children's size"
    return None


def packaging_only(title: str) -> bool:
    """A dust bag or a glasses case sold without what it came with."""
    if re.search(config.DUST_BAG, title) and not re.search(config.BAG_WORDS, re.sub(config.DUST_BAG, " ", title)):
        return True
    case = re.search(config.EYEWEAR_CASE, title)
    return bool(case) and not re.search(r"\b(?:with|includes?|including|plus|and|in)\b|\bw/|[&+]", title[:case.start()])


def names_brand(listing: Listing, brand: str) -> bool:
    """The brand is in the title or description, or in the title misspelled. eBay's search also returns other makers'
    things (a Quince bag for "Loewe bag"), which can't be priced as the brand. Poshmark sellers put the brand in its
    own field and often leave it out of the title, so this is for eBay only."""
    from job.scoring.signals import brand_in, misspelled_brand
    if not brand.strip() or not listing.site.startswith("ebay"):
        return True
    b = brand.lower().strip()
    known = (*config.BRAND_MISSPELLINGS.get(b, ()), *config.BRAND_ALIASES.get(b, ()))
    text = f"{listing.title} {listing.description}".lower()
    return brand_in(text, brand) or misspelled_brand(listing.title, brand) or any(m in text for m in known)


def _stemmed_other_item(search: Search, text: str) -> str | None:
    """The marketplaces' search stems words, so "belt" also finds belted dresses and shorts. A keyword that only
    turns up inside a longer word, and never on its own, means it's a different kind of item."""
    for kw in re.findall(r"[a-z]{4,}", (search.keywords or "").lower()):
        if re.search(rf"(?<![a-z]){kw}(?:s|es)?(?![a-z])", text):
            continue
        if re.search(rf"(?<![a-z]){kw}[a-z]+", text):
            return "a different item"
    return None


def passes_prefilter(search: Search, listing: Listing) -> tuple[bool, str]:
    if listing.price <= 0:
        return False, "no price"
    if listing.price > search.max_price:
        return False, "over max price"
    word = excluded(search, listing)
    if word:
        return False, f"excluded word '{word}'"
    if not names_brand(listing, search.brand):
        return False, "brand not named"
    ok, _ = size_matches(search, listing)
    if not ok:
        return False, "wrong size"
    return True, ""
