"""Sold watch: look again at listings seen a while ago (comps and deals) to learn which really sold.

This is the app's only free source of sold prices. eBay's getItem still answers for a while after a listing ends and
says whether it sold; Poshmark's listing endpoint says sold_out. Each search's comps feed its own active->sold factor
(see comps.calibrated_factor), and scripts/eval_pricing.py reports how the estimates compare.

Runs once a day (.github/workflows/sold-watch.yml): python -m job.watch [--dry-run]
"""
from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime, timedelta, timezone

import requests

from job import config, http
from job.db import DB
from job.fetchers import ebay
from job.models import SiteBlocked

log = logging.getLogger("snag.watch")
POSH_URL = "https://poshmark.com/vm-rest/posts/"


def posh_status(sess: requests.Session, item_id: str) -> dict:
    try:
        d = http.get(sess, "poshmark", POSH_URL + item_id).json()
    except requests.HTTPError as e:
        if e.response is not None and e.response.status_code in (404, 410):
            return {"status": "gone", "price": None, "ended_at": None}
        raise
    return parse_posh(d)


def parse_posh(d: dict) -> dict:
    d = d.get("data") if isinstance(d.get("data"), dict) else d
    inv = d.get("inventory") or {}
    try:
        price = float(d.get("price"))
    except (TypeError, ValueError):
        price = None
    st = str(inv.get("status") or "")
    sold = sum(int(q.get("quantity_sold") or 0) for q in inv.get("size_quantities") or [])
    if st == "sold_out" or sold > 0:
        return {"status": "sold", "price": price, "ended_at": inv.get("status_changed_at")}
    if st and st != "available":
        return {"status": "ended", "price": price, "ended_at": inv.get("status_changed_at")}
    return {"status": "active", "price": price, "ended_at": None}


def next_state(row: dict, result: dict, now: datetime) -> dict:
    """The patch for a watched row after one look. Still for sale: look again at the next checkpoint, or call it
    unsold after the last one."""
    checks = int(row.get("checks") or 0) + 1
    patch: dict = {"checks": checks, "last_checked_at": now.isoformat()}
    if result["status"] in ("sold", "ended", "gone"):
        patch["status"] = result["status"]
        patch["ended_at"] = result.get("ended_at")
        if result["status"] == "sold":
            patch["sold_price"] = result.get("price") if result.get("price") is not None else row.get("ask")
        return patch
    first = datetime.fromisoformat(str(row["first_seen_at"]).replace("Z", "+00:00"))
    later = [d for d in config.WATCH_CHECK_DAYS if first + timedelta(days=d) > now + timedelta(hours=1)]
    if later:
        patch["next_check_at"] = (first + timedelta(days=later[0])).isoformat()
    else:
        patch["status"] = "unsold"
    return patch


def run(dry_run: bool = False) -> dict:
    db = DB(dry_run=dry_run)
    sess = http.session()
    now = datetime.now(timezone.utc)
    counts: dict[str, int] = {}
    plan = [("ebay", config.WATCH_EBAY_PER_RUN, lambda i: ebay.item_status(sess, i)),
            ("poshmark", config.WATCH_POSHMARK_PER_RUN, lambda i: posh_status(sess, i))]
    for site, cap, look in plan:
        if site == "ebay" and not ebay.configured():
            continue
        for row in db.watch_due(site, cap):
            try:
                result = look(row["item_id"])
            except SiteBlocked as e:
                log.warning("%s blocked, stopping for today: %s", site, e)
                break
            except Exception as e:  # noqa: BLE001 - one bad item mustn't stop the rest
                log.warning("%s look failed for %s: %s", site, row["item_id"], e)
                continue
            patch = next_state(row, result, now)
            key = f"{site}:{patch.get('status', 'still for sale')}"
            counts[key] = counts.get(key, 0) + 1
            if not dry_run:
                db.watch_update(row, patch)
    log.info("sold watch: %s", counts or "nothing due")
    return counts


def main(argv: list[str] | None = None) -> int:
    from job.run import load_dotenv
    load_dotenv()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    run(args.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
