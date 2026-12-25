"""Every tunable number in one place. Edit here, not in the code."""
from __future__ import annotations

# ---------- comps ----------
COMP_ACTIVE_TO_SOLD = 0.85        # active asking prices run ~15% above what actually sells
COMP_IQR_K = 1.5                  # drop comps beyond 1.5 x IQR
COMP_MIN_SAMPLE = 5               # fewer usable comps than this -> no comp, listing skipped
COMP_MAX_AGE_HOURS = 24           # refresh daily
COMP_SAMPLE_LIMIT = 100           # eBay results pulled for the comp query

# Category: an eBay listing whose own category is rare among the search's comps (a tie in a belt search) isn't the
# item the comps price. Only judged once the comps are a big enough sample to say what the search finds.
CATEGORY_MIN_SAMPLE = 20
CATEGORY_MIN_SHARE = 0.05

# The low end of the comps (25th percentile asking, same sold factor). A deal that loses money there is too
# uncertain to buzz the phone: it stays in the feed, marked.
ALERT_NEEDS_LOW_END_PROFIT = 0.0

# Sold calibration: comps are watched (job/watch.py, daily) to see which really sell. Once enough have, each search
# gets its own active->sold factor instead of the global 0.85, pulled toward 0.85 while the sample is small.
CALIBRATION_MIN_SOLD = 8          # fewer sold comps than this: keep 0.85
CALIBRATION_PRIOR_N = 20          # weight of the 0.85 prior, in sold comps
CALIBRATION_OFFER_HAIRCUT = 0.95  # eBay shows the asking price of a sold item, not an accepted offer
CALIBRATION_BOUNDS = (0.6, 1.0)
CALIBRATION_WINDOW_DAYS = 60
WATCH_COMPS_PER_SEARCH = 20       # comps recorded per search each time its comps refresh (spread across prices)
WATCH_CHECK_DAYS = (10, 30)       # look again this many days after first seen; still for sale at the last: unsold
WATCH_EBAY_PER_RUN = 500          # getItem calls per daily watch run (Browse API allows 5,000/day in all)
WATCH_POSHMARK_PER_RUN = 30       # 3 s apart: 90 s

# ---------- shipping (USD) ----------
SHIPPING_DEFAULTS = {"accessories": 5, "tops": 8, "bottoms": 9, "outerwear": 12, "shoes": 15, "other": 6}
POSHMARK_FLAT_SHIPPING = 8.27     # buyer-paid flat label (2025-26 rate)
DEFAULT_FEE_PCT = 13.0

# ---------- eBay UK (only for users with settings.uk_buying) ----------
# Bought in pounds, resold in the US: prices are converted, comps and selling costs stay on eBay US.
GBP_USD_FALLBACK = 1.27           # used when the daily rate can't be fetched (1.276 on 2026-12-23)
GBP_USD_BOUNDS = (1.0, 1.8)       # a rate outside this is a bad answer, not a market move
UK_SHIPPING_GBP = {"accessories": 4, "tops": 4, "bottoms": 5, "outerwear": 7, "shoes": 6, "other": 4}  # when not stated
# ...and the search's own keywords in the words UK sellers use. A plain swap: on eBay UK "jumper" finds more than
# "sweater" or the OR of both (2026-12-24: Brora cashmere 463 / 307 / 180).
US_TO_UK_KEYWORDS = {"sweater": "jumper", "sweaters": "jumpers", "handbag": "bag"}
# UK words in a title, in the words US sellers use: a US "jumper" is a pinafore dress.
UK_TO_US_WORDS = {"jumper": "sweater", "jumpers": "sweaters", "trousers": "pants", "waistcoat": "vest", "bodywarmer": "vest"}

# ---------- seller signals (points, total capped at 100) ----------
SIGNAL_POINTS = {
    "misspelled_brand": 30,
    "few_photos": 15,          # <= 3 photos
    "new_or_low_rated_seller": 15,
    "open_to_offers": 15,      # the seller's own words: OBO / make an offer / best offer
    "best_offer": 0,           # eBay's Best Offer switch: on for most listings, so it says nothing (kept for the offer tip)
    "stale_listing": 15,       # listed > 30 days ago
    "brand_only_in_description": 25,
}
FEW_PHOTOS_MAX = 3
LOW_RATING_5STAR = 4.5
LOW_RATING_EBAY_PCT = 97.0        # eBay feedback % equivalent of < 4.5 stars
FEW_SALES = 10
STALE_DAYS = 30
OFFER_PHRASES = ("obo", "or best offer", "best offer", "make an offer", "make offer", "offers welcome", "open to offers")
FUZZY_BRAND_MIN = 75              # rapidfuzz ratio: >= this and not exact -> misspelling

# ---------- deal score ----------
# Discount alone can't tell a $15 flip from a $100 one at the same % off, so dollar profit has its own part.
W_DISCOUNT, W_PROFIT, W_SIGNAL, W_AI = 0.40, 0.20, 0.25, 0.15
DISCOUNT_FULL_MARKS_PCT = 70.0    # >= 70% under comp scores 100 on the discount component (was 50: everything maxed)
PROFIT_FULL_MARKS_USD = 75.0      # >= $75 estimated profit scores 100 on the profit component

# ---------- AI ----------
AI_DAILY_CAP = 50
AI_PER_RUN_MAX = 2                # baseline per run; quiet hours bank the unused budget (see ai_allowance)
AI_PER_RUN_CEILING = 6            # never more than this in one run, however much is banked
# The AI can veto a deal: these caps keep it out of alerts (default alert line is 70).
AI_FAKE_CONFIDENCE = 0.4          # authenticity below this -> "may be fake", score capped
AI_FAKE_CAP = 25
# Often-copied labels. Their bags, belts, sunglasses, scarves and shoes only alert once the photo check has looked
# and is at least this sure they're genuine. Coats and knitwear are copied far less, so they alert as before.
FAKE_PRONE_BRANDS = ("prada", "miu miu", "gucci", "fendi", "dior", "celine", "chloe", "loewe", "bottega veneta",
                     "saint laurent", "ysl", "burberry", "ferragamo", "mulberry", "vivienne westwood", "balenciaga",
                     "givenchy", "versace", "louis vuitton", "chanel", "hermes", "goyard")
FAKE_PRONE_CATEGORIES = ("accessories", "shoes")
AI_GENUINE_CONFIDENCE = 0.6
RECHECK_HOURS = 12                # stored deals still waiting for a photo check are picked up for this long
AI_FLAW_CAP = 60                  # real damage, or 3+ red flags -> stays in the feed, no alert
AI_FLAW_WORDS = ("damaged", "damage", "hole", "holes", "tear", "torn", "rip", "ripped", "broken",
                 "stain", "stains", "stained", "separat", "missing", "for parts", "pilling heavily",
                 "cracked", "smell", "odor", "moth")
AI_MIN_PRESCORE = 45              # don't spend AI calls on weak candidates
GEMINI_MODELS = ("gemini-flash-lite-latest", "gemini-3.5-flash-lite", "gemini-flash-latest")  # fastest free first (timed 2026-12-17)
GROQ_MODEL = "qwen/qwen3.8-27b"     # sees photos; Llama 4 Scout was retired (checked 2026-12-21)

# ---------- push ----------
MAX_PUSHES_PER_USER_PER_RUN = 4

# ---------- politeness ----------
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
REQUEST_TIMEOUT = 25
SECONDS_BETWEEN_REQUESTS = {"ebay": 0.5, "poshmark": 1.5, "depop": 3.0}
BACKOFF_HOURS_AFTER_BLOCK = 6     # a 403/429 pauses that site for this long
RESULTS_PER_QUERY = 50

# Always excluded, on top of each search's own exclude_keywords
GLOBAL_EXCLUDES = ("replica", "fake", "inspired", "dupe", "unbranded", "lot of", "bundle", "toddler", "baby",
                   "mystery box", "mystery bag", "wholesale", "reseller box", "grab bag")
# Global excludes that only make sense for clothes ("baby pink" is a phone-case colour).
CLOTHING_ONLY_EXCLUDES = ("toddler", "baby")
# Multi-item listings ("3 Hoodies XL", "set of 2") can't be flipped at single-item comps.
BUNDLE_PATTERNS = (
    r"\b(?:[2-9]|1\d|two|three|four|five)\s*(?:x\s*)?(?:hoodies|shirts|tees|t-shirts|sweaters|jumpers|sweatshirts|jackets|"
    r"pants|jeans|polos|items|pieces|pcs|pairs)\b",
    r"\b(?:set|pack|lot)\s+of\s+\d",
)
# Not clothing, though the brand is in the title: books about the brand, packaging, paper bags, display bits.
# Checked against the title only.
NON_APPAREL_PATTERNS = (
    r"\b(?:hardcover|paperback|coffee table book|magazine|catalog(?:ue)?|lookbook|poster)\b",
    r"\bbook\b(?!\s*bag)",
    r"\b(?:dust\s*bag|box|tags?|hangers?|receipt)\s+only\b",
    r"\b(?:empty|gift|shoe)\s+box\b",
    r"\b(?:paper|shopping|gift)\s+bags?\b",
    r"\b(?:sticker|decal|keychain|key\s*chain|patch(?:es)?)\b(?!\s+(?:on|logo|pocket))",
    # clothes for pets and dolls comp nothing like the real thing
    r"\b(?:dog|dogs|pet|puppy|cat)(?:'s)?\s+(?:chore\s+)?(?:jacket|coat|vest|hoodie|sweater|jumper|parka|harness|collar|bandana)\b",
    r"\bfor\s+(?:dogs|pets|puppies|cats)\b",
    r"\b(?:american girl|barbie|doll(?:'s)?)\b",
    # beauty-counter freebies and storage bags that turn up in designer bag searches
    r"\b(?:beauty|parfums?)\s+(?:\w+\s+){0,2}(?:pouch|bag|case|tote)\b",
    r"\b(?:beaut[ée]|parfums?)(?!\w)",
    r"\b(?:garment|wash|toiletry|toiletries|toilet|shaving|storage|shoe)\s+(?:\w+\s+)?bag\b",
    r"\bmake[- ]?up\b",
    r"\bkey\s*rings?\b",
    r"^(?!.*(?:\bwith\b|\bw/|&|\+|\band\b).*\bcharms?\b).*\bbag\s+charms?\b",   # "bag with bag charm" is a bag
    r"\bspare\b",
)
# The packaging sold on its own ("Miu Miu Dust Bag", "Dior Sunglasses Case"). Dropped unless the title also names the
# item or says the packaging comes with it ("Shoulder Bag, Dust Bag", "Sunglasses with Case").
DUST_BAG = r"\bdust(?:er)?\s*bags?\b"
BAG_WORDS = (r"\b(?:bags?|handbags?|totes?|clutch|purse|satchel|hobo|crossbody|backpack|baguette|pochette|wallet|shoes|"
             r"boots|heels|pumps|sandals|sneakers|trainers|flats|loafers|slingbacks?|mules|belt|scarf|sunglasses|jacket|coat|"
             r"dress|messenger|bucket)\b")
EYEWEAR_CASE = r"\b(?:sun|eye)\s*glass(?:es)?\s+(?:\w+\s+)?(?:case|box|pouch)\b"
# A part sold on its own (a detachable hood, a zip-in liner) isn't the jacket the comps are for. Only when the
# title names no whole garment: "jacket with hood" is a jacket.
PART_WORDS = r"\b(?:hood|liner|lining|collar|replacement\s+\w+)\b"
GARMENT_WORDS = (r"\b(?:jacket|coat|parka|anorak|gilet|hoodie|sweatshirt|sweater|jumper|shirt|tee|t-shirt|pullover|"
                 r"fleece|cardigan|blazer|overshirt|smock|poncho|dress|pants|jeans|shorts)\b")
# The photo check sometimes knows better than the title ("Kid 3Y" was a toddler jacket).
# Children's sizes comp far below adult ones. Plain "boys"/"girls" alone isn't enough (band names), so look
# for them next to a size, or for age sizes like "2-3 years" / "4T".
KIDS_PATTERNS = (
    r"\b\d{1,2}\s*(?:-|to)?\s*\d{0,2}\s*(?:years?|yrs?|months?|mos)\b(?!\s*old)",
    r"\b[2-6]t\b",
    r"\b(?:boys|girls|kids|youth|toddler|infant|junior|big kids|little kids)(?:'s|’s)?\s+(?:size\s+|sz\s+)?"
    r"(?:xxs|xs|s|m|l|xl|small|medium|large|\d{1,2})\b",
    r"\b(?:size|sz)\s+\d{1,2}\s*(?:boys|girls|kids|youth)\b",
    r"\b\d{1,2}\s?y\b",            # "3Y", "10Y" (Y2K has no number in front)
    r"\bage[sd]?\s+\d{1,2}\b",         # UK children's sizes: "Age 7-8"
    r"\bkids\b",                     # "kid" alone is left alone: kid leather
    r"\bjunior\b",                   # "Stone Island Junior" is the kids' line; "Juniors" (women's) doesn't match
)
# Knock-offs named after the brand ("Carhartt Style Jacket", "like Barbour"): a word after the brand that makes it
# a look, not the label, unless a style number follows ("Carhartt Style #J130"); and words that put it before.
LOOKALIKE_AFTER = ("style", "type", "look", "esque", "styled")
# Other labels that carry the brand's name and sell for far less.
BRAND_IMPOSTERS = {
    "gucci": ("paolo gucci",),
    "celine": ("celine dion",),
    "chloe": ("chloe & lex", "chloe and lex", "florence chloe", "chloe + isabel", "chloe & isabel", "chloe and isabel"),
    "loro piana": ("loro picano",),
    "mulberry": ("mulberry street", "mulberry silk"),
}
LOOKALIKE_BEFORE = ("like", "similar to", "compare to", "comparable to", "style of", "in the style of")
# A listing's own size field ("3T", "10Y", "Boys M") or a Poshmark department of Kids/Baby.
KIDS_SIZE_FIELD = r"^\s*(?:\d{1,2}\s*(?:t|y|yrs?|years?|mos?|months?)|nb|newborn|preemie)\b|\b(?:boys?|girls?|kids?|youth|toddler|infant|baby)\b"
KIDS_DEPARTMENTS = ("kids", "baby", "boys", "girls")
# The photo check sometimes knows better than the title ("Kid 3Y" was a toddler jacket).
AI_KIDS_WORDS = r"\b(?:toddler|kids|children'?s|child'?s|youth|baby|infant|boys'|girls'|boy's|girl's)\b"



# Common misspellings searched alongside the real brand on eBay (one request, OR syntax).
BRAND_MISSPELLINGS = {
    "ralph lauren": ["ralph loren", "ralf lauren", "raplh lauren", "ralph lauern"],
    "carhartt": ["carhart", "carharrt", "carheart"],
    "patagonia": ["patagucci", "patigonia", "patagona"],
    "arc'teryx": ["arcteryx", "arc teryx", "arcterix", "arcteryz"],
    "levi's": ["levis", "levi"],
    "nike": [],
    "stone island": ["stone islnd", "stoneisland"],
    "stussy": ["stussey", "stusy", "stüssy"],
    "barbour": ["barbor", "barbur", "barber wax"],
    "burberry": ["burberrys", "burbery", "burburry"],
}

# Shorter names sellers use for the brand. They count as naming it, but aren't added to the search.
BRAND_ALIASES = {
    "saint laurent": ("ysl",),
    "pringle of scotland": ("pringle",),
    "johnstons of elgin": ("johnstons", "johnston's", "johnston of elgin"),
    "vivienne westwood": ("westwood",),
}

# Size synonyms: canonical -> spellings that appear in titles/size fields
SIZE_SYNONYMS = {
    "XS": ["xs", "x-small", "xsmall", "extra small"],
    "S": ["s", "sm", "small"],
    "M": ["m", "med", "medium"],
    "L": ["l", "lg", "large"],
    "XL": ["xl", "x-large", "xlarge", "extra large"],
    "XXL": ["xxl", "2xl", "xx-large", "xxlarge"],
    "XXXL": ["xxxl", "3xl"],
}

# Listing-level comps (needs eBay): for the best few candidates each run, price the listing's own title on eBay
# and use that instead of the search-wide median when there are enough matches.
ITEM_COMPS_PER_RUN = 40         # ~1 eBay call each, shared between users in turn; 40 x 24 runs = 960 of the 5,000 a day
# Where the buyer pays the shipping label, the seller's side costs nothing (Poshmark's flat rate, Depop's labels).
BUYER_PAYS_SHIPPING = ("poshmark", "depop")
SIBLING_MIN_RAISE = 8           # ...and to price it higher than the whole search
SIBLING_MAX_RAISE = 1.5         # ...and never more than this times the whole search's median
SIBLING_MIN_SAMPLE = 5          # peers sharing a model word needed to price against them instead of the whole search
ITEM_COMP_MIN_SAMPLE = 5
ITEM_COMP_MAX_WORDS = 6

# A stored listing whose price falls by at least this much is re-scored (and can alert again).
PRICE_DROP_MIN_PCT = 10
PRICE_DROP_MIN_USD = 3
