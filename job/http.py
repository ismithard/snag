"""Polite HTTP: realistic UA, per-site spacing, backoff memory after 403/429."""
from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

from job import config
from job.models import SiteBlocked

log = logging.getLogger("snag.http")
STATE_DIR = Path(__file__).resolve().parent / ".state"
_last_call: dict[str, float] = {}


def _backoff_file() -> Path:
    STATE_DIR.mkdir(exist_ok=True)
    return STATE_DIR / "backoff.json"


def blocked_until(site: str) -> datetime | None:
    try:
        data = json.loads(_backoff_file().read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return None
    ts = data.get(site)
    if not ts:
        return None
    until = datetime.fromisoformat(ts)
    return until if until > datetime.now(timezone.utc) else None


def mark_blocked(site: str) -> None:
    f = _backoff_file()
    try:
        data = json.loads(f.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        data = {}
    data[site] = (datetime.now(timezone.utc) + timedelta(hours=config.BACKOFF_HOURS_AFTER_BLOCK)).isoformat()
    f.write_text(json.dumps(data))


def session() -> requests.Session:
    s = requests.Session()
    s.headers.update({
        "User-Agent": config.USER_AGENT,
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
    })
    return s


def get(sess: requests.Session, site: str, url: str, **kw) -> requests.Response:
    until = blocked_until(site)
    if until:
        raise SiteBlocked(f"{site} paused until {until:%H:%M} UTC after an earlier block")
    gap = config.SECONDS_BETWEEN_REQUESTS.get(site, 1.0)
    wait = _last_call.get(site, 0) + gap - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    kw.setdefault("timeout", config.REQUEST_TIMEOUT)
    resp = sess.get(url, **kw)
    _last_call[site] = time.monotonic()
    if resp.status_code in (403, 429) or "captcha" in resp.text[:2000].lower():
        mark_blocked(site)
        raise SiteBlocked(f"{site} answered {resp.status_code}; backing off {config.BACKOFF_HOURS_AFTER_BLOCK}h")
    resp.raise_for_status()
    return resp
