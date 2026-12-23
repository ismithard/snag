"""Web Push (VAPID) to the PWA's service worker."""
from __future__ import annotations

import json
import logging
import os

from pywebpush import WebPushException, webpush

log = logging.getLogger("snag.push")


def configured() -> bool:
    return bool(os.getenv("VAPID_PRIVATE_KEY") and os.getenv("VAPID_PUBLIC_KEY"))


def send(subscription: dict, payload: dict) -> str:
    """Returns 'ok', 'gone' (subscription expired: delete it) or 'error'."""
    try:
        webpush(
            subscription_info={"endpoint": subscription["endpoint"], "keys": subscription["keys"]},
            data=json.dumps(payload),
            vapid_private_key=os.environ["VAPID_PRIVATE_KEY"],
            vapid_claims={"sub": os.getenv("VAPID_SUBJECT", "mailto:snag-alerts@example.com")},
            ttl=3600,
            headers={"Urgency": "high"},
        )
        return "ok"
    except WebPushException as e:
        code = getattr(e.response, "status_code", None)
        if code in (404, 410):
            return "gone"
        log.warning("push failed (%s): %s", code, e)
        return "error"


def format_alert(title: str, price: float, profit: float | None, site: str, reason: str,
                 size: str | None = None) -> tuple[str, str]:
    site_name = {"ebay": "eBay", "poshmark": "Poshmark", "depop": "Depop"}.get(site, site)
    head = f"${price:,.0f} on {site_name}"
    if profit is not None:
        head += f" · ~${profit:,.0f} profit"
    body = title[:80] + (f" · size {size}" if size and size.lower() not in title.lower() else "")
    if reason:
        body += f"\n{reason}"
    return head, body
