"""Hourly pipeline: fetch -> dedupe -> normalise -> filter -> comps -> score -> AI -> write -> push.

    python -m job.run --dry-run                 # read-only, prints what it would do
    python -m job.run --site poshmark --search patagonia
    python -m job.run                           # the real thing (GitHub Actions / launchd)
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

if __package__ in (None, ""):  # allow `python job/run.py`
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from job import config, fx, http
from job.ai import check as ai
from job.db import DB
from job.fetchers import depop, ebay, poshmark
from job.models import Listing, Score, Search, SiteBlocked
from job.push import send as push
from job.scoring import comps as comps_mod
from job.scoring import filters
from job.scoring import score as scoring

log = logging.getLogger("snag")
ALL_SITES = ("ebay", "ebay_uk", "poshmark", "depop")


def load_dotenv() -> None:
    env = Path(__file__).resolve().parent.parent / ".env"
    if not env.exists():
        return
    for line in env.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            if v.strip() and not os.environ.get(k.strip()):
                os.environ[k.strip()] = v.strip().strip('"').strip("'")


@dataclass
class Candidate:
    search: Search
    listing: Listing
    score: Score
    size_verified: bool = True
    listing_id: str | None = None
    prior: dict | None = None      # the stored row when this is a price drop on a listing we already have


@dataclass
class RunStats:
    sites: dict = field(default_factory=lambda: {s: {"ok": 0, "failed": 0, "fetched": 0, "error": None} for s in ALL_SITES})
    candidates: int = 0
    saved: int = 0
    ai_calls: int = 0
    pushes: int = 0
    drops: int = 0


def site_enabled(site: str) -> tuple[bool, str]:
    if site in ebay.MARKETS:
        return (ebay.configured(), "no EBAY_CLIENT_ID/SECRET yet")
    if site == "depop":
        return (depop.enabled(), "disabled: Depop blocks non-browser clients (set DEPOP_ENABLED=1 to retry)")
    return True, ""


def wants_site(site: str, st: dict) -> bool:
    """eBay UK is only for users who buy there (settings.uk_buying)."""
    return site != "ebay_uk" or bool(st.get("uk_buying"))


def fair_order(candidates: list) -> list:
    """Best first, but users take turns, so one with many searches doesn't use up everyone's item comps and
    photo checks."""
    by_user: dict[str, list] = {}
    for c in sorted(candidates, key=lambda c: c.score.deal_score, reverse=True):
        by_user.setdefault(c.search.user_id, []).append(c)
    turns = [(i, n, c) for n, cs in enumerate(by_user.values()) for i, c in enumerate(cs)]
    return [c for _, _, c in sorted(turns, key=lambda t: t[:2])]


def check_order(candidates: list, settings: dict) -> list:
    """Who gets this run's photo checks: deals that would alert come first, because a designer piece can't alert
    without one. Users take turns within each group."""
    def could_alert(c) -> bool:
        line = int((settings.get(c.search.user_id) or {}).get("alert_threshold") or 70)
        return c.score.deal_score >= line and scoring.alertable(c.score)

    todo = [c for c in candidates if c.score.deal_score >= config.AI_MIN_PRESCORE and not c.score.ai]
    return fair_order([c for c in todo if could_alert(c)]) + fair_order([c for c in todo if not could_alert(c)])


def photo_check(db: DB, stats: RunStats, c: Candidate) -> dict | None:
    res = ai.check(c.listing, c.search.brand, c.score.comp_price, c.score.est_profit,
                   query=c.search.query, item=ai_item_phrase(c.search), not_item=ai_not_item_phrase(c.search))
    db.add_ai_call()
    stats.ai_calls += 1
    return res


def recheck_stored(db: DB, stats: RunStats, searches: list[Search], settings: dict, allowance: int) -> None:
    """Spend checks left over from the new deals on stored ones still waiting for theirs. One that passes goes out
    with the next digest (see DB.held_alerts)."""
    if allowance <= 0:
        return
    by_id = {s.id: s for s in searches}
    num = lambda v: float(v) if v is not None else None  # noqa: E731
    waiting = []
    for user_id, st in settings.items():
        for r in db.unchecked_deals(user_id, int(st.get("alert_threshold") or 70), allowance):
            search = by_id.get(r["search_id"])
            if not search:
                continue  # paused since
            l = Listing(r["site"], r["site_listing_id"], r["title"], float(r["price"]), r["url"],
                        description=r.get("description") or "", image_urls=r.get("image_urls") or [], size=r.get("size"))
            sc = Score(num(r["comp_price"]), num(r["comp_price"]), num(r["est_profit"]), num(r["discount_pct"]),
                       r["signal_score"] or 0, list(r["signals"] or []), r["deal_score"])
            waiting.append(Candidate(search, l, sc, listing_id=r["id"]))
    for c in fair_order(waiting)[:allowance]:
        res = photo_check(db, stats, c)
        if not res:
            continue
        if ai_drops(c.search, res):
            db.save_rejected(c.search.user_id, c.listing.site, c.listing.site_listing_id, "not the searched item")
            db.delete_listing(c.listing_id)
            continue
        scoring.apply_ai(c.score, res)
        scoring.mark_unproven(c.score, c.search.brand, c.search.category)
        db.save_verdict(c.listing_id, c.score)


def in_quiet_hours(st: dict, now: datetime | None = None) -> bool:
    q = st.get("quiet_hours") or {}
    if not q.get("start") or not q.get("end"):
        return False
    try:
        from zoneinfo import ZoneInfo
        local = (now or datetime.now(timezone.utc)).astimezone(ZoneInfo(st.get("timezone") or "America/Chicago"))
    except Exception:
        local = now or datetime.now(timezone.utc)
    cur = local.hour * 60 + local.minute
    sh, sm = map(int, q["start"].split(":"))
    eh, em = map(int, q["end"].split(":"))
    start, end = sh * 60 + sm, eh * 60 + em
    return start <= cur < end if start < end else (cur >= start or cur < end)


def comp_from_row(row: dict) -> comps_mod.SearchComp:
    num = lambda v: float(v) if v is not None else None  # noqa: E731
    return comps_mod.SearchComp(
        median=num(row.get("median_active_price")), n=int(row.get("sample_size") or 0),
        p25=num(row.get("p25")), p75=num(row.get("p75")),
        factor=num(row.get("sold_factor")) or config.COMP_ACTIVE_TO_SOLD,
        categories=row.get("categories") or {}, brands=row.get("brands") or [], source=row.get("source") or "ebay")


def watch_rows(items: list, query: str, kind: str = "comp", k: int = config.WATCH_COMPS_PER_SEARCH) -> list[dict]:
    """Up to k of these comps, spread evenly across the price range, to look at again in a few days."""
    items = sorted((i for i in items if i.item_id), key=lambda i: i.price)
    if len(items) > k:
        step = len(items) / k
        items = [items[int(j * step)] for j in range(k)]
    first = (datetime.now(timezone.utc) + timedelta(days=config.WATCH_CHECK_DAYS[0])).isoformat()
    return [{"site": "ebay", "item_id": i.item_id, "query": query, "kind": kind, "title": i.title[:200],
             "ask": i.price, "leaf_id": i.leaf_id, "next_check_at": first} for i in items]


def deal_watch_rows(cands: list) -> list[dict]:
    first = (datetime.now(timezone.utc) + timedelta(days=config.WATCH_CHECK_DAYS[0])).isoformat()
    return [{"site": c.listing.site, "item_id": c.listing.site_listing_id, "query": c.search.query.lower(),
             "kind": "deal", "title": c.listing.title[:200], "ask": c.listing.price, "leaf_id": comps_mod.leaf_of(c.listing),
             "next_check_at": first} for c in cands if c.listing.site in ("ebay", "poshmark")]


def get_comp(db: DB, sess, search: Search, posh_prices: list[float] | None, use_ebay: bool,
             stats: RunStats) -> comps_mod.SearchComp:
    cached = db.comp(search.id)
    if cached and cached.get("computed_at"):
        age = datetime.now(timezone.utc) - datetime.fromisoformat(cached["computed_at"].replace("Z", "+00:00"))
        fresh = age.total_seconds() < config.COMP_MAX_AGE_HOURS * 3600
        # an eBay comp is preferred: replace a Poshmark-based one once eBay is available. One saved before comps
        # kept their categories is refreshed once, so the category check has something to go on.
        stale_kind = use_ebay and (cached.get("source") != "ebay" or cached.get("categories") is None)
        if fresh and not stale_kind:
            return comp_from_row(cached)
    comp = comps_mod.SearchComp()
    if use_ebay:
        try:
            brands = ebay.brand_values(sess, search) if search.is_clothing else []
            items = ebay.fetch_comp_items(sess, search, condition="used" if search.is_clothing else None,
                                          brands=brands or None)
            if brands and len(items) < config.COMP_MIN_SAMPLE:
                # eBay's Brand filter sometimes matches almost nothing: price against the plain search instead
                log.info("brand filter found %d comps for %r: retrying without it", len(items), search.label)
                brands = []
                items = ebay.fetch_comp_items(sess, search, condition="used" if search.is_clothing else None)
            p25, median, p75, n = comps_mod.spread([i.price for i in items])
            cats: dict[str, dict] = {}
            for i in items:
                if i.leaf_id:
                    cats.setdefault(i.leaf_id, {"name": i.leaf_name, "n": 0})["n"] += 1
            factor, n_sold = comps_mod.calibrated_factor(*db.watch_sample(search.query.lower(),
                                                                          config.CALIBRATION_WINDOW_DAYS))
            comp = comps_mod.SearchComp(median, n, p25, p75, factor, cats, brands, "ebay")
            if n_sold:
                log.info("sold factor %r: %.3f from %d sold comps", search.label, factor, n_sold)
            try:
                db.watch_add(watch_rows(items, search.query.lower()))
            except Exception as e:  # noqa: BLE001 - learning only
                log.warning("couldn't record comps to watch for %r: %s", search.label, e)
        except Exception as e:  # noqa: BLE001
            log.warning("ebay comps failed for %r: %s", search.label, e)
    if comp.median is None and posh_prices:
        p25, median, p75, n = comps_mod.spread(posh_prices)
        comp = comps_mod.SearchComp(median, n, p25, p75, source="poshmark")
    if comp.median is not None or comp.n:
        db.save_comp(search.id, comp)
    log.info("comp %r: median %s (%s-%s) from %d %s listings", search.label, comp.median, comp.p25, comp.p75,
             comp.n, comp.source)
    return comp


CATEGORY_WORD = {"outerwear": "outerwear (jacket or coat)", "tops": "top", "bottoms": "bottoms",
                 "shoes": "pair of shoes", "accessories": "accessory"}


def ai_item_phrase(search: Search) -> str:
    if not search.is_clothing:
        return "the whole item itself"
    return f"a whole adult {CATEGORY_WORD.get(search.category, 'clothing')} item"


def ai_not_item_phrase(search: Search) -> str:
    if not search.is_clothing:
        return "a different kind of item, or a part or add-on for it sold alone"
    return "a part sold alone (detachable hood, liner), a different kind of item, or a children's piece"


def ai_drops(search: Search, verdict: dict) -> bool:
    """The photo check says it's not what was searched for (or, for clothes, a children's piece)."""
    return scoring.ai_says_wrong_item(verdict) or (search.is_clothing and scoring.ai_says_kids(verdict))


def run(args) -> int:
    db = DB(dry_run=args.dry_run)
    if getattr(args, "min_gap", 0) and not args.dry_run:
        gap = db.minutes_since_last_run()
        if gap is not None and gap < args.min_gap:
            log.info("last scan finished %.0f min ago (under %d): skipping, one scan an hour", gap, args.min_gap)
            return 0
    stats = RunStats()
    sess = http.session()
    sites = [s for s in (args.site or ALL_SITES)]
    active_sites = []
    for s in sites:
        ok, why = site_enabled(s)
        if ok:
            active_sites.append(s)
        else:
            stats.sites[s]["error"] = why
            log.info("skipping %s: %s", s, why)

    searches = db.searches(args.search)
    settings = db.settings()
    run_id = db.start_run(args.runner)
    log.info("run %s: %d searches, sites=%s, dry_run=%s", run_id, len(searches), active_sites, args.dry_run)

    cache: dict[tuple, object] = {}
    blocked: set[str] = set()

    def ebay_up() -> bool:
        """eBay US prices everything, UK listings included, so scanning either marketplace turns its comps on."""
        return any(s in active_sites for s in ebay.MARKETS) and not blocked & set(ebay.MARKETS)

    candidates: list[Candidate] = []
    search_comps: dict[str, comps_mod.SearchComp] = {}

    for search in searches:
        st = settings.get(search.user_id, {})
        fetched: list[Listing] = []
        posh_prices: list[float] | None = None
        peers: list[Listing] = []
        for site in active_sites:
            if site in blocked or not wants_site(site, st):
                continue
            key = (site, search.query.lower(), search.max_price)
            try:
                if key not in cache:
                    if site == "ebay":
                        cache[key] = (ebay.fetch(sess, search), None)
                    elif site == "ebay_uk":
                        cache[key] = (ebay.fetch(sess, search, site, fx.gbp_usd(sess)), None)
                    elif site == "poshmark":
                        cache[key] = poshmark.fetch(sess, search)
                    else:
                        cache[key] = (depop.fetch(sess, search), None)
                got, pool = cache[key]  # type: ignore[misc]
                if pool:
                    peers = pool
                    posh_prices = [x.price for x in pool]
                fetched += got
                stats.sites[site]["ok"] += 1
                stats.sites[site]["fetched"] += len(got)
            except SiteBlocked as e:
                log.warning("%s blocked: %s", site, e)
                blocked.add(site)
                stats.sites[site]["failed"] += 1
                stats.sites[site]["error"] = str(e)
            except Exception as e:  # noqa: BLE001 - one site failing must not stop the others
                log.exception("%s failed for %r", site, search.label)
                stats.sites[site]["failed"] += 1
                stats.sites[site]["error"] = f"{type(e).__name__}: {e}"[:300]

        comp = get_comp(db, sess, search, posh_prices, ebay_up(), stats)
        search_comps[search.id] = comp
        # Without eBay, a search-wide median prices a $40 fleece like a $300 shell: price each listing against
        # the results that share its model word instead, when there are enough. (With eBay, item comps do this.)
        use_siblings = bool(peers) and not (ebay_up() and ebay.configured())
        # Siblings may lift a price only so far above the comp this search would otherwise use.
        search_median = None
        if use_siblings:
            search_median = comp.median if comp.median else comps_mod.median_active(posh_prices or [])[0]

        before = len(candidates)
        matched = 0
        by_site: dict[str, list[Listing]] = {}
        for l in fetched:
            by_site.setdefault(l.site, []).append(l)
        for site, ls in by_site.items():
            seen = db.seen(search.user_id, site, [l.site_listing_id for l in ls])
            rejected = db.rejected(search.user_id, site, [l.site_listing_id for l in ls])
            for l in ls:
                if l.site_listing_id in rejected and still_rejected(rejected[l.site_listing_id], l):
                    continue  # the photo check, or its own eBay comp, already threw it out
                ok, why = filters.passes_prefilter(search, l)
                if not ok:
                    continue
                matched += 1
                prior = seen.get(l.site_listing_id)
                if prior and not price_dropped(prior, l):
                    continue
                sib = comps_mod.sibling_comp(l, peers, search, search_median) if use_siblings else None
                if sib:
                    sc = scoring.score_listing(l, search, comps_mod.comp_price(sib[0], comp.factor), st, factor=comp.factor)
                else:
                    sc = scoring.score_listing(l, search, comp.price, st, low=comp.low, high=comp.high, factor=comp.factor)
                if sib:
                    sc.comp_basis, sc.comp_n, sc.comp_word = "similar", sib[1], sib[2]
                    log.info("similar comp %r: %s from %d saying %r (search-wide %s)", l.title[:50], sc.comp_price, sib[1], sib[2], comp)
                if search.is_clothing and comps_mod.off_category(l, comp.categories):
                    if site == "ebay_uk":
                        continue  # its UK category id can't find its own kind on eBay US
                    sc.signals.append(OTHER_CATEGORY_SIGNAL)  # must be priced against its own kind (item comps) or go
                if prior:
                    sc.signals.append("price_drop")
                    if prior.get("ai"):
                        scoring.apply_ai(sc, prior["ai"])  # same photos, same verdict: don't spend another check
                if (sc.est_profit is None or sc.est_profit < search.min_profit) and not prior:
                    continue
                _, verified = filters.size_matches(search, l)
                if not verified:
                    sc.signals.append("size_unverified")
                candidates.append(Candidate(search, l, sc, verified, prior=prior))
        if any(stats.sites[x]["ok"] for x in active_sites):
            try:
                db.save_search_scan(search.id, {
                    "at": datetime.now(timezone.utc).isoformat(), "under_max": len(fetched),
                    "matched": matched, "new_deals": len(candidates) - before,
                })
            except Exception:  # noqa: BLE001 - informational only
                log.warning("couldn't save scan stats for %r", search.label)

    # The same listing can match two of a user's searches: keep the best-scoring one so it shows and alerts once.
    best: dict[tuple[str, str, str], Candidate] = {}
    for c in candidates:
        k = (c.search.user_id, c.listing.site, c.listing.site_listing_id)
        if k not in best or c.score.deal_score > best[k].score.deal_score:
            best[k] = c
    candidates = list(best.values())

    # ---------- listing-level comps: price the best few against eBay matches for their own titles ----------
    if ebay_up() and ebay.configured():
        candidates = refine_with_item_comps(sess, candidates, settings, db=db, search_comps=search_comps)
    else:  # no way to price an off-kind listing against its own kind this run
        candidates = [c for c in candidates if OTHER_CATEGORY_SIGNAL not in c.score.signals]
    stats.candidates = len(candidates)

    # ---------- AI on the top few ----------
    if not args.no_ai and ai.available() and (not args.dry_run or args.ai):
        budget = config.AI_DAILY_CAP - db.ai_calls_today()
        now = datetime.now(timezone.utc)
        allowance = scoring.ai_allowance(budget, 24 - now.hour)
        for c in check_order(candidates, settings)[:allowance]:
            res = photo_check(db, stats, c)
            if res:
                scoring.apply_ai(c.score, res)
        wrong = [c for c in candidates if c.score.ai and ai_drops(c.search, c.score.ai)]
        for c in wrong:
            log.info("photo check says it isn't the searched item (or is children's): dropping %r", c.listing.title)
            try:
                db.save_rejected(c.search.user_id, c.listing.site, c.listing.site_listing_id,
                                 "children's" if c.search.is_clothing and scoring.ai_says_kids(c.score.ai) else "not the searched item")
            except Exception as e:  # noqa: BLE001 - worst case it's checked again next hour
                log.warning("couldn't remember reject %r: %s", c.listing.title[:50], e)
        candidates = [c for c in candidates if c not in wrong]
        stats.candidates = len(candidates)
        try:
            recheck_stored(db, stats, searches, settings, allowance - stats.ai_calls)
        except Exception as e:  # noqa: BLE001 - they stay in the feed, unalerted
            log.warning("couldn't photo-check waiting deals: %s", e)
    for c in candidates:
        scoring.mark_unproven(c.score, c.search.brand, c.search.category)

    # ---------- write ----------
    new_deals: list[Candidate] = []
    for c in candidates:
        if not args.dry_run:
            try:
                if c.prior:
                    db.update_price(c.prior["id"], c.listing, c.score, float(c.prior["price"]))
                    c.listing_id = c.prior["id"]
                    stats.drops += 1
                    continue
                c.listing_id = db.save_listing(c.search.id, c.listing, c.score)
                if c.listing_id:
                    stats.saved += 1
                    new_deals.append(c)
            except Exception:  # noqa: BLE001
                log.exception("save failed for %s", c.listing.url)

    # Look at the new deals again in a few days: did they sell, and how fast? (learning only)
    try:
        db.watch_add(deal_watch_rows(new_deals))
    except Exception as e:  # noqa: BLE001
        log.warning("couldn't record deals to watch: %s", e)

    # ---------- push ----------
    if not args.dry_run and push.configured():
        by_user: dict[str, list[Candidate]] = {u: [] for u in settings}
        for c in candidates:
            st = settings.get(c.search.user_id, {})
            saved_drop = bool(c.prior and c.prior.get("action") == "saved")  # they wanted it: tell them it's cheaper
            # a likely fake, damage, a loss at the low end of the comps, or a designer piece no photo check has passed
            vetoed = not scoring.alertable(c.score, wanted=saved_drop)
            if c.listing_id and not vetoed and (saved_drop or c.score.deal_score >= int(st.get("alert_threshold") or 70)):
                by_user.setdefault(c.search.user_id, []).append(c)
        for user_id, cs in by_user.items():
            st = settings.get(user_id, {})
            if in_quiet_hours(st):
                log.info("quiet hours for %s: %d alerts held for the feed", user_id[:8], len(cs))
                continue
            subs = db.push_subscriptions(user_id)
            if not subs:
                continue
            held = [h for h in db.held_alerts(user_id, int(st.get("alert_threshold") or 70))
                    if h["id"] not in {c.listing_id for c in cs}]
            if held:
                stats.pushes += send_digest(db, subs, held)
            if not cs:
                continue
            cs.sort(key=lambda c: c.score.deal_score, reverse=True)
            send_now = cs[: config.MAX_PUSHES_PER_USER_PER_RUN]
            extra = len(cs) - len(send_now)
            alerted = []
            for i, c in enumerate(send_now):
                reason = c.score.ai_reason or reason_from_signals(c.score)
                if c.prior:
                    was = f"Price cut from ${float(c.prior['price']):,.0f}"
                    reason = f"{'Saved deal. ' if c.prior.get('action') == 'saved' else ''}{was}. {reason}".strip()
                head, body = push.format_alert(c.listing.title, c.listing.price, c.score.est_profit,
                                               c.listing.site, reason, c.listing.size, c.listing.orig_price)
                if i == len(send_now) - 1 and extra > 0:
                    body += f"\n+{extra} more in Snag"
                payload = {"title": head, "body": body, "url": f"/?listing={c.listing_id}",
                           "image": c.listing.image_urls[0] if c.listing.image_urls else None,
                           "tag": c.listing_id}
                for sub in subs:
                    r = push.send(sub, payload)
                    if r == "gone":
                        db.delete_subscription(sub["id"])
                    elif r == "ok":
                        stats.pushes += 1
                alerted.append(c.listing_id)
            db.mark_alerted([c.listing_id for c in cs if c.listing_id])  # the "+N more" ones count as told

    # ---------- Sunday recap ----------
    if not args.dry_run and push.configured():
        for user_id, st in settings.items():
            if in_quiet_hours(st) or not recap_due(st):
                continue
            subs = db.push_subscriptions(user_id)
            if not subs:
                continue
            try:
                msg = recap_message(*db.week_for(user_id), st)
                if msg:
                    for sub in subs:
                        if push.send(sub, {"title": msg[0], "body": msg[1], "url": "/", "tag": "snag-recap"}) == "ok":
                            stats.pushes += 1
                db.mark_recap(user_id)
            except Exception:  # noqa: BLE001 - a nicety; never fail the run for it
                log.exception("weekly recap failed for %s", user_id[:8])

    summary = {
        "sites": stats.sites, "searches": len(searches), "candidates": stats.candidates,
        "saved": stats.saved, "ai_calls": stats.ai_calls, "pushes": stats.pushes, "price_drops": stats.drops,
    }
    db.finish_run(run_id, summary)
    try:
        db.cleanup()
    except Exception:  # noqa: BLE001
        log.exception("cleanup failed")

    print_report(candidates, stats, args.dry_run)
    worked = any(v["ok"] for v in stats.sites.values())
    return 0 if worked or not active_sites else 1


def price_dropped(prior: dict, l: Listing) -> bool:
    """A real cut on a listing we already have, on one they haven't dismissed or bought."""
    if prior.get("action") in ("dismissed", "bought") or prior.get("price") is None:
        return False
    old = float(prior["price"])
    return old - l.price >= max(config.PRICE_DROP_MIN_USD, old * config.PRICE_DROP_MIN_PCT / 100)


BELOW_MIN_PROFIT = "below min profit"
OTHER_CATEGORY = "other category"
OTHER_CATEGORY_SIGNAL = "other_category"


def still_rejected(row: dict, l: Listing) -> bool:
    """Photo-check rejects stay out. An item-comp reject (below min profit) stays out at the price it was judged at,
    and comes back for another look after a real price cut (the same 10% / $3 rule as a feed price drop)."""
    if row.get("reason") != BELOW_MIN_PROFIT:
        return True
    return row.get("price") is not None and not price_dropped({"price": row["price"]}, l)


def refine_with_item_comps(sess, candidates: list[Candidate], settings: dict[str, dict],
                           db: DB | None = None, search_comps: dict | None = None) -> list[Candidate]:
    """A search-wide median can't tell a $150 Detroit jacket from a $40 basic one. For the top candidates,
    search eBay for the listing's own title; with enough matches, re-score against that and drop deals that
    no longer clear the search's minimum profit. Those drops are remembered (with their price) so the same
    listings don't take this run's item-comp slots again next hour and the held-back ones get their turn."""
    ranked = fair_order(candidates)
    top = ranked[: config.ITEM_COMPS_PER_RUN]
    # New listings past the budget would be stored at the search-wide price (a $20 beanie at a $60 median).
    # Hold them back: they aren't stored, so next hour they're new again and get their own comp then.
    # Price drops are already stored and stay in.
    held = [c for c in ranked[config.ITEM_COMPS_PER_RUN:] if not c.prior]
    if held:
        log.info("item comps: %d new listings held for a later run", len(held))
    for c in top:
        q = comps_mod.item_query(comps_mod.us_title(c.listing), c.search.brand)
        sc_ = (search_comps or {}).get(c.search.id) or comps_mod.SearchComp()
        # Same eBay category as the listing itself when it's on eBay; else the categories this search's comps are in.
        leaf = comps_mod.leaf_of(c.listing) if c.search.is_clothing else None
        try:
            p25, median, p75, n = comps_mod.spread(ebay.fetch_comp_prices(
                sess, c.search, q, gender=comps_mod.gender_of(c.listing.title), condition=comps_mod.condition_of(c.listing),
                category=leaf, brands=sc_.brands or None,
                leafs=None if leaf or not c.search.is_clothing else comps_mod.common_leafs(sc_.categories)))
        except Exception as e:  # noqa: BLE001
            log.warning("item comps failed for %r: %s", q, e)
            continue
        if median is None or n < config.ITEM_COMP_MIN_SAMPLE:
            continue
        extra = [s for s in c.score.signals if s in ("size_unverified", "price_drop", OTHER_CATEGORY_SIGNAL)]
        f = sc_.factor
        new = scoring.score_listing(c.listing, c.search, comps_mod.comp_price(median, f), settings.get(c.search.user_id, {}),
                                    low=comps_mod.comp_price(p25, f), high=comps_mod.comp_price(p75, f), factor=f)
        new.signals = [*new.signals, *extra]
        if c.prior and c.prior.get("ai"):
            scoring.apply_ai(new, c.prior["ai"])
        new.comp_basis, new.comp_n = "listing", n
        log.info("item comp %r: %s from %d (was %s)", q, new.comp_price, n, c.score.comp_price)
        c.score = new
    # A different kind of item from the search (a tie in a belt search) can't keep the search-wide price: priced
    # against its own kind above, or dropped. New ones past the budget are held back below anyway.
    unpriced = [c for c in top if OTHER_CATEGORY_SIGNAL in c.score.signals and c.score.comp_basis != "listing"
                and not c.prior]
    for c in unpriced:
        log.info("other kind of item, no comps of its own: dropping %r", c.listing.title[:60])
        if db is not None:
            try:
                db.save_rejected(c.search.user_id, c.listing.site, c.listing.site_listing_id, OTHER_CATEGORY,
                                 price=c.listing.price)
            except Exception as e:  # noqa: BLE001
                log.warning("couldn't remember category reject %r: %s", c.listing.title[:50], e)
    unpriced_ids = {id(c) for c in unpriced}
    top = [c for c in top if id(c) not in unpriced_ids]
    priced_out = [c for c in top if c.score.est_profit is None or c.score.est_profit < c.search.min_profit]
    if priced_out:
        log.info("item comps: %d priced below min profit, remembered", len(priced_out))
    for c in priced_out:
        if db is None:
            continue
        try:
            db.save_rejected(c.search.user_id, c.listing.site, c.listing.site_listing_id, BELOW_MIN_PROFIT,
                             price=c.listing.price)
        except Exception as e:  # noqa: BLE001 - worst case it's re-priced next hour
            log.warning("couldn't remember item-comp drop %r: %s", c.listing.title[:50], e)
    held_ids = {id(c) for c in held} | unpriced_ids
    for c in candidates:
        c.score.signals = [x for x in c.score.signals if x != OTHER_CATEGORY_SIGNAL]
    return [c for c in candidates if id(c) not in held_ids
            and c.score.est_profit is not None and c.score.est_profit >= c.search.min_profit]


def recap_due(st: dict, now: datetime | None = None) -> bool:
    """Sunday between 6 and 10pm their time, once a week."""
    from zoneinfo import ZoneInfo
    now = now or datetime.now(timezone.utc)
    try:
        local = now.astimezone(ZoneInfo(st.get("timezone") or "America/Chicago"))
    except Exception:  # noqa: BLE001
        local = now
    if local.weekday() != 6 or not (18 <= local.hour < 22):
        return False
    last = st.get("last_recap_at")
    if last:
        last_dt = datetime.fromisoformat(str(last).replace("Z", "+00:00"))
        if (now - last_dt).total_seconds() < 5 * 86400:
            return False
    return True


def recap_message(deals: list[dict], sold: list[dict], st: dict) -> tuple[str, str] | None:
    deals = [d for d in deals if not {"ai_suspect", "ai_flaws", *scoring.UNPROVEN} & set(d.get("signals") or [])]
    if not deals and not sold:
        return None
    fee = float(st.get("fee_pct") or config.DEFAULT_FEE_PCT) / 100
    lines = []
    if sold:
        profit = 0.0
        for f in sold:
            paid = f.get("paid")
            paid = float(paid) if paid is not None else float(f["price"]) + float(f.get("shipping_cost") or 0)
            sp = float(f["sold_price"])
            profit += sp - sp * fee - scoring.shipping_estimate(f.get("category") or "tops", st.get("shipping_estimates")) - paid
        lines.append(f"You sold {len(sold)} flip{'s' if len(sold) != 1 else ''} for ~${profit:,.0f} profit.")
    if deals:
        best = deals[0]
        site = push.SITE_NAMES.get(best["site"], best["site"])
        p = f" (~${float(best['est_profit']):,.0f} profit)" if best.get("est_profit") is not None else ""
        lines.append(f"Best find: {best['title'][:60]} for {push.price_text(best['price'], best.get('orig_price'))} on {site}{p}.")
    head = f"Your week: {len(deals)} deal{'s' if len(deals) != 1 else ''} found"
    return head, "\n".join(lines)


def send_digest(db: DB, subs: list[dict], held: list[dict]) -> int:
    """One notification for deals held back: overnight, or until the photo check had passed them."""
    best = held[0]
    site = push.SITE_NAMES.get(best["site"], best["site"])
    n = len(held)
    head = f"{n} deal{'s' if n != 1 else ''} held back for you"
    profit = f", ~${float(best['est_profit']):,.0f} profit" if best.get("est_profit") is not None else ""
    body = f"Best: {push.price_text(best['price'], best.get('orig_price'))} on {site}{profit}\n{best['title'][:80]}"
    payload = {"title": head, "body": body, "url": "/" if n > 1 else f"/?listing={best['id']}",
               "image": (best.get("image_urls") or [None])[0], "tag": "snag-digest"}
    sent = 0
    for sub in subs:
        r = push.send(sub, payload)
        if r == "gone":
            db.delete_subscription(sub["id"])
        elif r == "ok":
            sent += 1
    db.mark_alerted([h["id"] for h in held])
    return sent


SIGNAL_WORDS = {
    "misspelled_brand": "misspelled brand",
    "brand_only_in_description": "brand missing from title",
    "few_photos": "few photos",
    "new_or_low_rated_seller": "new seller",
    "open_to_offers": "open to offers",
    "stale_listing": "listed 30+ days",
}  # price_drop is said in full by the alert itself


def reason_from_signals(s: Score) -> str:
    parts = []
    if s.discount_pct is not None:
        parts.append(f"{s.discount_pct:.0f}% under comps")
    parts += [SIGNAL_WORDS[x] for x in s.signals if x in SIGNAL_WORDS]
    return ", ".join(parts[:3])


def print_report(cands: list[Candidate], stats: RunStats, dry: bool) -> None:
    print()
    print("=" * 96)
    print(f"{'DRY RUN - nothing written, nothing pushed' if dry else 'RUN COMPLETE'}")
    for site, v in stats.sites.items():
        print(f"  {site:9} ok={v['ok']:<3} failed={v['failed']:<3} fetched={v['fetched']:<4} {v['error'] or ''}")
    print(f"  candidates={stats.candidates} saved={stats.saved} price_drops={stats.drops} ai_calls={stats.ai_calls} pushes={stats.pushes}")
    print("-" * 96)
    for c in sorted(cands, key=lambda c: c.score.deal_score, reverse=True)[:25]:
        s = c.score
        print(f"{s.deal_score:>3}  ${c.listing.price:>6.2f}  comp ${s.comp_price or 0:>6.2f}  profit ${s.est_profit or 0:>6.2f}"
              f"  {c.listing.site:8}  {c.listing.title[:44]:44}  {','.join(s.signals)[:30]}")
        if s.ai_reason:
            print(f"     AI: {s.ai_reason}")
    print("=" * 96)


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    p = argparse.ArgumentParser(description="Snag hourly deal scan")
    p.add_argument("--dry-run", action="store_true", help="no DB writes, no pushes; print results")
    p.add_argument("--site", action="append", choices=ALL_SITES, help="limit to a site (repeatable)")
    p.add_argument("--search", help="limit to one search (id or part of its label)")
    p.add_argument("--no-ai", action="store_true", help="skip the AI check")
    p.add_argument("--ai", action="store_true", help="allow AI calls during --dry-run (they count toward the cap)")
    p.add_argument("--min-gap", type=int, default=0, metavar="MINUTES",
                   help="skip if a scan finished less than this long ago (for scheduled triggers)")
    p.add_argument("--runner", default=os.getenv("SNAG_RUNNER", "local"), help="label stored with the run")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    t0 = time.time()
    code = run(args)
    log.info("finished in %.1fs", time.time() - t0)
    return code


if __name__ == "__main__":
    sys.exit(main())
