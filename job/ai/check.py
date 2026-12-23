"""Optional AI sanity check on the best candidates. Gemini free tier first, Groq as fallback.

Any failure (no key, quota, bad JSON) returns None and the deal score is renormalised without AI.
"""
from __future__ import annotations

import base64
import json
import logging
import os

import requests

from job import config
from job.models import Listing

log = logging.getLogger("snag.ai")

PROMPT = """You are helping a secondhand reseller judge a listing.
Brand searched: {brand}
Title: {title}
Size: {size}
Price: ${price:.2f}
Our estimate: it resells for about ${resale}, leaving about ${profit} profit after fees and shipping.
Description: {description}

Look at the photo and text. The price maths is already done: don't repeat the price or call it a great deal.
Reply with JSON only:
{{"matches_search": true if this is {item} of the kind searched for ("{query}");
   false for {not_item},
 "authenticity_confidence": number 0-1 (how likely this is genuine {brand}),
 "condition": short phrase,
 "exact_model": the specific model/line if identifiable, else "",
 "red_flags": list of short strings (fake tags, wrong logo, damage, misleading title...),
 "one_line_reason": under 90 characters, plain words: name what it is and the one thing a reseller should
   know that the numbers can't show (a sought-after detail, the exact line, or the catch). For example
   "Sherpa-lined shirt jac, tag and snaps look right" or "Women's cut, resells below the men's version"}}"""

SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "authenticity_confidence": {"type": "NUMBER"},
        "condition": {"type": "STRING"},
        "exact_model": {"type": "STRING"},
        "red_flags": {"type": "ARRAY", "items": {"type": "STRING"}},
        "one_line_reason": {"type": "STRING"},
        "matches_search": {"type": "BOOLEAN"},
    },
    "required": ["matches_search", "authenticity_confidence", "condition", "exact_model", "red_flags", "one_line_reason"],
}


def available() -> bool:
    return bool(os.getenv("GEMINI_API_KEY") or os.getenv("GROQ_API_KEY"))


def _image_b64(url: str) -> tuple[str, str] | None:
    try:
        r = requests.get(url, timeout=15, headers={"User-Agent": config.USER_AGENT})
        r.raise_for_status()
        if len(r.content) > 4_000_000:
            return None
        mime = r.headers.get("content-type", "image/jpeg").split(";")[0]
        return mime, base64.b64encode(r.content).decode()
    except requests.RequestException:
        return None


def _clean(d: dict) -> dict:
    return {
        "authenticity_confidence": max(0.0, min(1.0, float(d.get("authenticity_confidence") or 0))),
        "condition": str(d.get("condition") or "")[:80],
        "exact_model": str(d.get("exact_model") or "")[:80],
        "red_flags": [str(x)[:80] for x in (d.get("red_flags") or [])][:5],
        "one_line_reason": str(d.get("one_line_reason") or "")[:120],
        **({"matches_search": d["matches_search"]} if isinstance(d.get("matches_search"), bool) else {}),
    }


def _gemini(prompt: str, image: tuple[str, str] | None) -> dict | None:
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        return None
    parts: list[dict] = [{"text": prompt}]
    if image:
        parts.append({"inline_data": {"mime_type": image[0], "data": image[1]}})
    body = {
        "contents": [{"parts": parts}],
        "generationConfig": {"responseMimeType": "application/json", "responseSchema": SCHEMA, "temperature": 0.2},
    }
    for model in config.GEMINI_MODELS:
        try:
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                params={"key": key}, json=body, timeout=30,
            )
            if r.status_code in (404, 429, 403, 503):
                log.warning("gemini %s -> %s, trying next model", model, r.status_code)
                continue
            r.raise_for_status()
            text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
            return _clean(json.loads(text))
        except (requests.RequestException, KeyError, IndexError, ValueError) as e:
            log.warning("gemini %s failed: %s", model, e)
    return None


def _groq(prompt: str, image_url: str | None) -> dict | None:
    key = os.getenv("GROQ_API_KEY")
    if not key:
        return None
    content: list[dict] = [{"type": "text", "text": prompt}]
    if image_url:
        content.append({"type": "image_url", "image_url": {"url": image_url}})
    try:
        r = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            json={"model": config.GROQ_MODEL, "messages": [{"role": "user", "content": content}],
                  "response_format": {"type": "json_object"}, "temperature": 0.2},
            timeout=45,
        )
        r.raise_for_status()
        return _clean(json.loads(r.json()["choices"][0]["message"]["content"]))
    except (requests.RequestException, KeyError, IndexError, ValueError) as e:
        log.warning("groq failed: %s", e)
        return None


def check(listing: Listing, brand: str, resale: float | None = None, profit: float | None = None,
          query: str = "", item: str = "a whole adult clothing item",
          not_item: str = "a part sold alone (detachable hood, liner), a different kind of item, or a children's piece"
          ) -> dict | None:
    prompt = PROMPT.format(brand=brand, query=query or brand, item=item, not_item=not_item, title=listing.title, price=listing.price, size=listing.size or "not stated",
                           resale=f"{resale:,.0f}" if resale else "?", profit=f"{profit:,.0f}" if profit is not None else "?",
                           description=(listing.description or "(none)")[:1200])
    first = listing.image_urls[0] if listing.image_urls else None
    result = _gemini(prompt, _image_b64(first) if first else None)
    if result is None:
        result = _groq(prompt, first)
    return result
