"""GBP -> USD, once per run, from the European Central Bank's daily rates (frankfurter.dev: free, no key)."""
from __future__ import annotations

import logging

import requests

from job import config

log = logging.getLogger("snag.fx")
URL = "https://api.frankfurter.dev/v1/latest"
_rate: float | None = None


def gbp_usd(sess: requests.Session) -> float:
    global _rate
    if _rate is None:
        try:
            r = sess.get(URL, params={"base": "GBP", "symbols": "USD"}, timeout=10)
            r.raise_for_status()
            rate = float(r.json()["rates"]["USD"])
            lo, hi = config.GBP_USD_BOUNDS
            if not lo <= rate <= hi:
                raise ValueError(f"implausible rate {rate}")
            _rate = rate
        except Exception as e:  # noqa: BLE001 - a slightly old rate beats no UK deals
            log.warning("exchange rate lookup failed, using %.2f: %s", config.GBP_USD_FALLBACK, e)
            _rate = config.GBP_USD_FALLBACK
        log.info("GBP to USD: %.4f", _rate)
    return _rate
