"""Thin Supabase (PostgREST) client using the service-role key. Dry-run mode never writes."""
from __future__ import annotations

import logging
import os
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

from job import config
from job.models import Listing, Score, Search
from job.scoring.score import NO_ALERT_SIGNALS

log = logging.getLogger("snag.db")
ROOT = Path(__file__).resolve().parent.parent


class DB:
    def __init__(self, dry_run: bool = False):
        self.url = os.getenv("SUPABASE_URL", "").rstrip("/")
        key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
        self.enabled = bool(self.url and key)
        self.dry_run = dry_run
        self.s = requests.Session()
        self.s.headers.update({"apikey": key, "Authorization": f"Bearer {key}", "Content-Type": "application/json"})
        self._ai_calls_dry = 0

    # ---------- low level ----------
    def _get(self, table: str, params: dict) -> list[dict]:
        r = self.s.get(f"{self.url}/rest/v1/{table}", params=params, timeout=30)
        r.raise_for_status()
        return r.json()

    def _write(self, method: str, table: str, body: Any = None, params: dict | None = None,
               prefer: str = "return=representation") -> list[dict]:
        if self.dry_run:
            return []
        r = self.s.request(method, f"{self.url}/rest/v1/{table}", json=body, params=params or {},
                           headers={"Prefer": prefer}, timeout=30)
        if r.status_code >= 300:
            raise RuntimeError(f"{method} {table} -> {r.status_code}: {r.text[:300]}")
        return r.json() if r.text else []

    # ---------- searches & settings ----------
    def searches(self, only: str | None = None) -> list[Search]:
        if not self.enabled:
            return self._fixture_searches(only)
        params = {"select": "*", "active": "eq.true", "order": "created_at"}
        rows = self._get("searches", params)
        out = [Search.from_row(r) for r in rows]
        if only:
            out = [s for s in out if s.id == only or only.lower() in s.label.lower()]
        return out

    def _fixture_searches(self, only: str | None) -> list[Search]:
        """No DB credentials: use the preloaded templates from seed.sql so dry runs still work."""
        seed = (ROOT / "supabase" / "seed.sql").read_text()
        out = []
        for i, m in enumerate(re.finditer(r"\(\s*'((?:[^']|'')*)',\s*'((?:[^']|'')*)',\s*'((?:[^']|'')*)',\s*'((?:[^']|'')*)',\s*'((?:[^']|'')*)',\s*'(\w+)',\s*([\d.]+),\s*([\d.]+)\)", seed)):
            g = [x.replace("''", "'") for x in m.groups()]
            out.append(Search(id=f"fixture-{i}", user_id="fixture-user", label=g[0], brand=g[1], keywords=g[2],
                              exclude_keywords=g[3], size=g[4], category=g[5], max_price=float(g[6]), min_profit=float(g[7])))
        if only:
            out = [s for s in out if only.lower() in s.label.lower() or s.id == only]
        return out

    def settings(self) -> dict[str, dict]:
        if not self.enabled:
            return {}
        return {r["user_id"]: r for r in self._get("settings", {"select": "*"})}

    # ---------- dedupe ----------
    def seen(self, user_id: str, site: str, ids: list[str]) -> dict[str, dict]:
        """Listings this user already has (under any of their searches), keyed by site_listing_id,
        with the stored price, their action and the AI verdict, for dedupe and price-drop checks."""
        if not self.enabled or not ids:
            return {}
        seen: dict[str, dict] = {}
        for i in range(0, len(ids), 80):
            chunk = ids[i:i + 80]
            quoted = ",".join('"' + x.replace('"', "") + '"' for x in chunk)
            rows = self._get("feed", {"select": "id,site_listing_id,price,action,ai", "user_id": f"eq.{user_id}",
                                      "site": f"eq.{site}", "site_listing_id": f"in.({quoted})"})
            seen |= {r["site_listing_id"]: r for r in rows}
        return seen

    def rejected(self, user_id: str, site: str, ids: list[str]) -> dict[str, dict]:
        """Of these listing ids, the ones already thrown out for this user (by the photo check, or by an item comp
        below min profit), each with its reason and the price it was judged at."""
        if not self.enabled or not ids:
            return {}
        out: dict[str, dict] = {}
        for i in range(0, len(ids), 80):
            quoted = ",".join('"' + x.replace('"', "") + '"' for x in ids[i:i + 80])
            rows = self._get("rejected_listings", {"select": "site_listing_id,reason,price", "user_id": f"eq.{user_id}",
                                                   "site": f"eq.{site}", "site_listing_id": f"in.({quoted})"})
            out |= {r["site_listing_id"]: {"reason": r.get("reason"), "price": r.get("price")} for r in rows}
        return out

    def save_rejected(self, user_id: str, site: str, site_listing_id: str, reason: str,
                      price: float | None = None) -> None:
        """Remember a reject so it isn't re-checked next hour: a photo-check reject would cost another AI call, an
        item-comp one another eBay call. A later verdict on the same listing (after a price cut) replaces it."""
        if not self.enabled:
            return
        self._write("POST", "rejected_listings",
                    {"user_id": user_id, "site": site, "site_listing_id": site_listing_id, "reason": reason,
                     "price": price},
                    params={"on_conflict": "user_id,site,site_listing_id"},
                    prefer="resolution=merge-duplicates,return=minimal")

    def update_price(self, listing_id: str, l: Listing, s: Score, old_price: float) -> None:
        now = datetime.now(timezone.utc).isoformat()
        self._write("PATCH", "listings", {"price": l.price, "shipping_cost": l.shipping_cost, "prev_price": old_price,
                                          "orig_price": l.orig_price,
                                          "price_dropped_at": now},
                    params={"id": f"eq.{listing_id}"}, prefer="return=minimal")
        self._write("PATCH", "scores", {
            "comp_price": s.comp_price, "est_resale": s.est_resale, "est_profit": s.est_profit,
            "discount_pct": s.discount_pct, "signal_score": s.signal_score, "signals": s.signals,
            "ai_score": s.ai_score, "ai_reason": s.ai_reason, "ai": s.ai, "deal_score": s.deal_score,
            "comp_basis": s.comp_basis, "comp_n": s.comp_n, "comp_word": s.comp_word, "alerted_at": None, "scored_at": now,
            "comp_low": s.comp_low, "comp_high": s.comp_high, "comp_factor": s.comp_factor,
        }, params={"listing_id": f"eq.{listing_id}"}, prefer="return=minimal")

    def save_search_scan(self, search_id: str, scan: dict) -> None:
        self._write("PATCH", "searches", {"last_scan": scan}, params={"id": f"eq.{search_id}"}, prefer="return=minimal")

    # ---------- weekly recap ----------
    def week_for(self, user_id: str) -> tuple[list[dict], list[dict]]:
        """(deals found in the last 7 days, flips sold in the last 7 days) for one user."""
        since = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
        deals = self._get("feed", {"select": "id,title,price,orig_price,est_profit,site,signals", "user_id": f"eq.{user_id}",
                                   "first_seen_at": f"gt.{since}", "order": "est_profit.desc.nullslast",
                                   "limit": "500"})
        sold = self._get("feed", {"select": "id,title,price,shipping_cost,paid,sold_price,category",
                                  "user_id": f"eq.{user_id}", "action": "eq.bought", "sold_at": f"gt.{since}"})
        return deals, sold

    def mark_recap(self, user_id: str) -> None:
        self._write("PATCH", "settings", {"last_recap_at": datetime.now(timezone.utc).isoformat()},
                    params={"user_id": f"eq.{user_id}"}, prefer="return=minimal")

    # ---------- comps ----------
    def comp(self, search_id: str) -> dict | None:
        if not self.enabled:
            return None
        rows = self._get("comps", {"select": "*", "search_id": f"eq.{search_id}"})
        return rows[0] if rows else None

    def save_comp(self, search_id: str, c) -> None:
        """c: a comps.SearchComp."""
        self._write("POST", "comps", {"search_id": search_id, "median_active_price": c.median, "sample_size": c.n,
                                      "source": c.source, "computed_at": datetime.now(timezone.utc).isoformat(),
                                      "p25": c.p25, "p75": c.p75, "categories": c.categories, "brands": c.brands,
                                      "sold_factor": c.factor},
                    params={"on_conflict": "search_id"}, prefer="resolution=merge-duplicates,return=minimal")

    # ---------- sold watch ----------
    def watch_add(self, rows: list[dict]) -> None:
        """Listings to look at again later, to learn which sell. Already-watched ones are left as they are."""
        if rows and self.enabled:
            self._write("POST", "price_watch", rows, params={"on_conflict": "site,item_id,query"},
                        prefer="resolution=ignore-duplicates,return=minimal")

    def watch_sample(self, query: str, days: int) -> tuple[list[float], list[float]]:
        """(asking prices of every looked-at comp for this query, asking prices of the ones that sold)."""
        if not self.enabled:
            return [], []
        since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        rows = self._get("price_watch", {"select": "ask,status", "query": f"eq.{query}", "kind": "eq.comp",
                                         "checks": "gt.0", "status": "neq.gone", "first_seen_at": f"gt.{since}",
                                         "limit": "5000"})
        return [float(r["ask"]) for r in rows], [float(r["ask"]) for r in rows if r["status"] == "sold"]

    def watch_due(self, site: str, limit: int) -> list[dict]:
        if not self.enabled:
            return []
        return self._get("price_watch", {"select": "*", "site": f"eq.{site}", "status": "eq.watching",
                                         "next_check_at": f"lte.{datetime.now(timezone.utc).isoformat()}",
                                         "order": "next_check_at", "limit": str(limit)})

    def watch_update(self, row: dict, patch: dict) -> None:
        self._write("PATCH", "price_watch", patch, params={
            "site": f"eq.{row['site']}", "item_id": f"eq.{row['item_id']}", "query": f"eq.{row['query']}"},
            prefer="return=minimal")

    # ---------- listings & scores ----------
    def save_listing(self, search_id: str, l: Listing, s: Score) -> str | None:
        row = {
            "site": l.site, "site_listing_id": l.site_listing_id, "search_id": search_id, "title": l.title[:300],
            "description": (l.description or "")[:4000], "price": l.price, "shipping_cost": l.shipping_cost,
            "url": l.url, "image_urls": l.image_urls[:12], "size": l.size, "seller_name": l.seller_name,
            "seller_rating": l.seller_rating, "seller_sales_count": l.seller_sales_count,
            "listed_at": l.listed_at.isoformat() if l.listed_at else None, "raw": l.raw,
            "orig_price": l.orig_price, "orig_currency": l.orig_currency,
        }
        res = self._write("POST", "listings", row, params={"on_conflict": "site,site_listing_id,search_id"},
                          prefer="resolution=ignore-duplicates,return=representation")
        if not res:
            return None
        lid = res[0]["id"]
        self._write("POST", "scores", {
            "listing_id": lid, "comp_price": s.comp_price, "est_resale": s.est_resale, "est_profit": s.est_profit,
            "discount_pct": s.discount_pct, "signal_score": s.signal_score, "signals": s.signals,
            "ai_score": s.ai_score, "ai_reason": s.ai_reason, "ai": s.ai, "deal_score": s.deal_score,
            "comp_basis": s.comp_basis, "comp_n": s.comp_n, "comp_word": s.comp_word,
            "comp_low": s.comp_low, "comp_high": s.comp_high, "comp_factor": s.comp_factor,
        }, prefer="return=minimal")
        return lid

    def mark_alerted(self, listing_ids: list[str]) -> None:
        if listing_ids:
            self._write("PATCH", "scores", {"alerted_at": datetime.now(timezone.utc).isoformat()},
                        params={"listing_id": f"in.({','.join(listing_ids)})"}, prefer="return=minimal")

    def held_alerts(self, user_id: str, threshold: int, hours: int = 12) -> list[dict]:
        """Alert-worthy deals from the last few hours that never went out (quiet hours, no subscription yet)."""
        if not self.enabled:
            return []
        since = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
        return self._get("feed", {
            "select": "id,title,price,orig_price,est_profit,site,deal_score,image_urls",
            "user_id": f"eq.{user_id}", "alerted_at": "is.null", "action": "is.null",
            "deal_score": f"gte.{threshold}", "first_seen_at": f"gt.{since}",
            "signals": f"not.ov.{{{','.join(NO_ALERT_SIGNALS)}}}", "order": "deal_score.desc", "limit": "50",
        })

    def unchecked_deals(self, user_id: str, threshold: int, limit: int) -> list[dict]:
        """Recent deals good enough to alert on that only lack a photo check, best first."""
        if not self.enabled or self.dry_run or limit <= 0:
            return []
        since = (datetime.now(timezone.utc) - timedelta(hours=config.RECHECK_HOURS)).isoformat()
        vetoes = ",".join(s for s in NO_ALERT_SIGNALS if s != "ai_unchecked")
        return self._get("feed", {
            "select": "id,site,site_listing_id,search_id,title,description,price,url,image_urls,size,comp_price,est_profit,"
                      "discount_pct,signal_score,signals,deal_score",
            "user_id": f"eq.{user_id}", "action": "is.null", "alerted_at": "is.null",
            "deal_score": f"gte.{threshold}", "first_seen_at": f"gt.{since}",
            "and": f"(signals.cs.{{ai_unchecked}},signals.not.ov.{{{vetoes}}})",
            "order": "deal_score.desc", "limit": str(limit),
        })

    def save_verdict(self, listing_id: str, s: Score) -> None:
        self._write("PATCH", "scores", {"signals": s.signals, "ai_score": s.ai_score, "ai_reason": s.ai_reason,
                                        "ai": s.ai, "deal_score": s.deal_score},
                    params={"listing_id": f"eq.{listing_id}"}, prefer="return=minimal")

    def delete_listing(self, listing_id: str) -> None:
        self._write("DELETE", "listings", params={"id": f"eq.{listing_id}"}, prefer="return=minimal")

    # ---------- push ----------
    def push_subscriptions(self, user_id: str) -> list[dict]:
        if not self.enabled:
            return []
        return self._get("push_subscriptions", {"select": "*", "user_id": f"eq.{user_id}"})

    def delete_subscription(self, sub_id: str) -> None:
        self._write("DELETE", "push_subscriptions", params={"id": f"eq.{sub_id}"}, prefer="return=minimal")

    # ---------- AI budget ----------
    def ai_calls_today(self) -> int:
        if not self.enabled or self.dry_run:
            return self._ai_calls_dry
        rows = self._get("ai_usage", {"select": "calls", "day": f"eq.{date.today().isoformat()}"})
        return rows[0]["calls"] if rows else 0

    def add_ai_call(self) -> None:
        if not self.enabled or self.dry_run:
            self._ai_calls_dry += 1
            return
        n = self.ai_calls_today() + 1
        self._write("POST", "ai_usage", {"day": date.today().isoformat(), "calls": n},
                    params={"on_conflict": "day"}, prefer="resolution=merge-duplicates,return=minimal")

    # ---------- bookkeeping ----------
    def minutes_since_last_run(self) -> float | None:
        """Minutes since the last scan that wrote anything finished (None if there's never been one)."""
        if not self.enabled:
            return None
        rows = self._get("job_runs", {"select": "finished_at", "finished_at": "not.is.null", "order": "id.desc", "limit": "1"})
        if not rows:
            return None
        done = datetime.fromisoformat(rows[0]["finished_at"].replace("Z", "+00:00"))
        return (datetime.now(timezone.utc) - done).total_seconds() / 60

    def start_run(self, runner: str) -> int | None:
        res = self._write("POST", "job_runs", {"runner": runner})
        return res[0]["id"] if res else None

    def finish_run(self, run_id: int | None, summary: dict) -> None:
        if run_id is None:
            return
        self._write("PATCH", "job_runs", {"finished_at": datetime.now(timezone.utc).isoformat(), "summary": summary},
                    params={"id": f"eq.{run_id}"}, prefer="return=minimal")

    def cleanup(self, days: int = 21) -> None:
        """Keep the free 500 MB database small: drop old listings nobody saved or bought."""
        if not self.enabled or self.dry_run:
            return
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        acted = {r["listing_id"] for r in self._get("actions", {"select": "listing_id", "action": "in.(saved,bought)"})}
        old = self._get("listings", {"select": "id", "first_seen_at": f"lt.{cutoff}", "limit": "1000"})
        doomed = [r["id"] for r in old if r["id"] not in acted]
        for i in range(0, len(doomed), 100):
            self._write("DELETE", "listings", params={"id": f"in.({','.join(doomed[i:i + 100])})"}, prefer="return=minimal")
        self._write("DELETE", "job_runs", params={"started_at": f"lt.{cutoff}"}, prefer="return=minimal")
        self._write("DELETE", "rejected_listings", params={"created_at": f"lt.{cutoff}"}, prefer="return=minimal")
        old_watch = (datetime.now(timezone.utc) - timedelta(days=90)).isoformat()
        self._write("DELETE", "price_watch", params={"first_seen_at": f"lt.{old_watch}", "status": "neq.watching"},
                    prefer="return=minimal")
