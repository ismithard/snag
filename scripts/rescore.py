"""Re-score stored deals after a change to the weights in job/config.py, so the feed, the score breakdown and
Settings' "alerts last week" all follow the new formula. Uses only what's stored (discount, profit, signals,
photo-check score): no marketplace or AI calls. Already-sent alerts are left as sent.

    .venv/bin/python scripts/rescore.py            # show what would change
    .venv/bin/python scripts/rescore.py --apply    # write it
"""
import re
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import envfile  # noqa: E402  (scripts/ is on the path when run as a script)
from job import config  # noqa: E402
from job.scoring import score  # noqa: E402

e = envfile.load()


def sql(q: str):
    r = requests.post(f"https://api.supabase.com/v1/projects/{e['SUPABASE_PROJECT_REF']}/database/query",
                      headers={"Authorization": "Bearer " + e["SUPABASE_ACCESS_TOKEN"]}, json={"query": q}, timeout=120)
    r.raise_for_status()
    return r.json()


def offer_signals(sigs: list[str], site: str, text: str, raw: dict) -> list[str]:
    """Until 2026-12-18 eBay's Best Offer switch counted as 'open to offers'. Now only the seller's own words do."""
    out = [s for s in sigs if s not in ("open_to_offers", "best_offer")]
    if any(re.search(rf"\b{re.escape(p)}\b", text.lower()) for p in config.OFFER_PHRASES):
        out.append("open_to_offers")
    elif site.startswith("ebay") and "BEST_OFFER" in ((raw or {}).get("buyingOptions") or []):
        out.append("best_offer")
    return out


def main(apply: bool) -> None:
    rows = sql("""select s.listing_id, s.discount_pct, s.est_profit, s.signals, s.ai_score, s.deal_score, s.ai,
                         l.site, l.title, l.description, l.raw, q.brand, q.category
                  from scores s join listings l on l.id = s.listing_id join searches q on q.id = l.search_id""")
    changes = []
    for r in rows:
        sigs = offer_signals(list(r["signals"] or []), r["site"], f"{r['title']}\n{r['description'] or ''}", r["raw"])
        held = score.Score(None, None, None, None, 0, sigs, 0, ai=r["ai"])
        score.mark_unproven(held, r["brand"], r["category"])   # designer pieces no photo check has passed
        sigs = held.signals
        num = lambda v: float(v) if v is not None else None  # noqa: E731
        sig_score, deal = score.rescore(num(r["discount_pct"]), sigs, r["ai_score"], num(r["est_profit"]))
        if deal != r["deal_score"] or sorted(sigs) != sorted(r["signals"] or []):
            changes.append((r["listing_id"], sig_score, deal, sigs, r["deal_score"], r["title"]))
    for _, _, new, _, old, title in sorted(changes, key=lambda c: -c[2]):
        print(f"{old:>3} -> {new:>3}  {title[:70]}")
    print(f"{len(changes)} of {len(rows)} rows change ({sum(c[2] != c[4] for c in changes)} get a new score)")
    if apply and changes:
        values = ",".join(
            f"('{lid}'::uuid, {sig}, {deal}, array[{','.join(repr(s) for s in sigs)}]::text[])" for lid, sig, deal, sigs, _, _ in changes)
        sql(f"""update scores s set signal_score = v.sig, deal_score = v.deal, signals = v.sigs
                from (values {values}) as v(id, sig, deal, sigs) where s.listing_id = v.id""")
        print("applied")


if __name__ == "__main__":
    main("--apply" in sys.argv)
