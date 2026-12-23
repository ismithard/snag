"""How good are Snag's resale estimates? Measured against real sold prices, never guessed.

    make eval-pricing             # sold watch + bought ledger (no marketplace requests)
    make eval-pricing LIVE=1      # also price every row of eval/golden.csv on eBay now (one request each)

Three sources of truth, best first:
  1. The Bought ledger: what a flip really sold for (actions.sold_price) against what Snag said it would.
  2. eval/golden.csv: sold prices looked up by hand (eBay sold listings, the reseller's own sales history).
  3. The sold watch: comps seen once and looked at again 10 and 30 days later (job/watch.py). Per search it shows how
     many sell, and what the ones that sold asked against all of them: the active->sold factor each search uses.

A change to the pricing rules should make these numbers better. If it doesn't, it doesn't go in.
"""
from __future__ import annotations

import argparse
import csv
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from job import config  # noqa: E402
from job.run import load_dotenv  # noqa: E402
from job.scoring import comps  # noqa: E402

GOLDEN = ROOT / "eval" / "golden.csv"


def pct_err(est: float, truth: float) -> float:
    return (est - truth) / truth * 100


def summarise(name: str, errs: list[float]) -> None:
    if not errs:
        print(f"  {name}: no data yet")
        return
    mape = statistics.mean(abs(e) for e in errs)
    bias = statistics.median(errs)
    within = sum(abs(e) <= 20 for e in errs) / len(errs) * 100
    print(f"  {name}: n={len(errs)}  mean abs error {mape:.0f}%  median bias {bias:+.0f}%  within 20%: {within:.0f}%")


def ledger(db) -> None:
    print("\nBought ledger (Snag's estimate vs what it really sold for)")
    rows = db._get("feed", {"select": "title,comp_price,comp_low,comp_high,sold_price", "action": "eq.bought",
                            "sold_price": "not.is.null", "limit": "1000"})
    errs, inside = [], 0
    for r in rows:
        if r["comp_price"] is None:
            continue
        est, truth = float(r["comp_price"]), float(r["sold_price"])
        errs.append(pct_err(est, truth))
        if r["comp_low"] is not None and r["comp_high"] is not None:
            inside += float(r["comp_low"]) <= truth <= float(r["comp_high"])
    summarise("estimate", errs)
    if errs:
        print(f"  sold inside the low-high range: {inside} of {len(errs)}")


def watch_report(db) -> None:
    print("\nSold watch (comps looked at again 10 and 30 days after they were seen)")
    rows = db._get("price_watch", {"select": "query,kind,status,ask,sold_price,checks", "limit": "20000"})
    if not rows:
        print("  nothing watched yet: comps are recorded when a search's comps refresh, checked from day 10")
        return
    by_q: dict[str, list[dict]] = {}
    for r in rows:
        by_q.setdefault(r["query"], []).append(r)
    print(f"  {'search':34} {'watched':>7} {'looked':>6} {'sold':>5} {'sell-thru':>9} {'factor':>7}")
    for q, rs in sorted(by_q.items()):
        comp_rows = [r for r in rs if r["kind"] == "comp"]
        looked = [r for r in comp_rows if int(r["checks"] or 0) > 0 and r["status"] != "gone"]
        sold = [r for r in looked if r["status"] == "sold"]
        f, n = comps.calibrated_factor([float(r["ask"]) for r in looked], [float(r["ask"]) for r in sold])
        thru = f"{len(sold) / len(looked) * 100:.0f}%" if looked else "-"
        fac = f"{f:.2f}" if n >= config.CALIBRATION_MIN_SOLD else "0.85*"
        print(f"  {q[:34]:34} {len(comp_rows):7} {len(looked):6} {len(sold):5} {thru:>9} {fac:>7}")
    print("  * still the 0.85 default: fewer than", config.CALIBRATION_MIN_SOLD, "sold comps")
    deals = [r for r in rows if r["kind"] == "deal" and int(r["checks"] or 0) > 0 and r["status"] != "gone"]
    if deals:
        sold = [r for r in deals if r["status"] == "sold"]
        print(f"\n  Deals Snag showed that sold within the watch: {len(sold)} of {len(deals)} looked at"
              " (someone else bought them: the price really was good)")


def golden(sess, live: bool) -> None:
    print("\nGolden set (eval/golden.csv: hand-checked sold prices)")
    if not GOLDEN.exists():
        print("  no eval/golden.csv yet (see eval/README.md)")
        return
    rows = [r for r in csv.DictReader(GOLDEN.open()) if (r.get("sold_price") or "").strip()]
    print(f"  {len(rows)} rows")
    if not live:
        print("  run with LIVE=1 to price them on eBay now and compare")
        return
    from job.fetchers import ebay
    from job.models import Search
    strategies: dict[str, list[float]] = {"median x 0.85 (live rule)": [], "25th percentile": [], "median": []}
    for r in rows:
        s = Search(id="eval", user_id="eval", label="eval", brand=r["brand"], keywords="", category=r.get("category") or "tops",
                   max_price=10_000)
        q = comps.item_query(r["title"], r["brand"])
        p25, med, _p75, n = comps.spread(ebay.fetch_comp_prices(sess, s, q, gender=comps.gender_of(r["title"])))
        truth = float(r["sold_price"])
        if med is None:
            print(f"  - too few comps for {r['title'][:50]!r}")
            continue
        strategies["median x 0.85 (live rule)"].append(pct_err(med * config.COMP_ACTIVE_TO_SOLD, truth))
        strategies["25th percentile"].append(pct_err(p25, truth))
        strategies["median"].append(pct_err(med, truth))
    for name, errs in strategies.items():
        summarise(name, errs)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--live", action="store_true", help="price eval/golden.csv on eBay now")
    args = ap.parse_args()
    load_dotenv()
    from job import http
    from job.db import DB
    db = DB(dry_run=True)
    if not db.enabled:
        print("No Supabase credentials in .env")
        return 1
    ledger(db)
    watch_report(db)
    golden(http.session(), args.live)
    return 0


if __name__ == "__main__":
    sys.exit(main())
