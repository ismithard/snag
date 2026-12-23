"""Add someone to Snag (e.g. the friend at Christmas).

    make add-user EMAIL=friend@example.com
    make add-user EMAIL=friend@example.com TRANSFER_FROM=you@example.com   # hand over your searches + settings
    .venv/bin/python scripts/add_user.py --reset-password friend@example.com
    .venv/bin/python scripts/add_user.py --delete test@example.com

Creating the account fires the database trigger that gives them default settings and the ten preloaded
searches. The script prints a sign-in password to pass on (by text, in person): Supabase's free email
sender only delivers to members of your Supabase org, so we don't rely on email at all.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import requests

import envfile
from passwords import make_password

APP_URL_KEY = "SITE_URL"


class Admin:
    def __init__(self) -> None:
        env = envfile.load()
        self.url = env["SUPABASE_URL"].rstrip("/")
        key = env["SUPABASE_SERVICE_ROLE_KEY"]
        self.h = {"apikey": key, "Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        self.app_url = env.get(APP_URL_KEY, "")

    def find_user(self, email: str) -> dict | None:
        page = 1
        while True:
            r = requests.get(f"{self.url}/auth/v1/admin/users", headers=self.h,
                             params={"page": page, "per_page": 200}, timeout=30)
            r.raise_for_status()
            users = r.json().get("users", [])
            for u in users:
                if (u.get("email") or "").lower() == email.lower():
                    return u
            if len(users) < 200:
                return None
            page += 1

    def create_user(self, email: str, password: str) -> dict:
        r = requests.post(f"{self.url}/auth/v1/admin/users", headers=self.h,
                          json={"email": email, "password": password, "email_confirm": True}, timeout=30)
        if r.status_code >= 300:
            sys.exit(f"Couldn't create {email}: {r.status_code} {r.text}")
        return r.json()

    def set_password(self, user_id: str, password: str) -> None:
        r = requests.put(f"{self.url}/auth/v1/admin/users/{user_id}", headers=self.h,
                         json={"password": password}, timeout=30)
        r.raise_for_status()

    def delete_user(self, user_id: str) -> None:
        r = requests.delete(f"{self.url}/auth/v1/admin/users/{user_id}", headers=self.h, timeout=30)
        r.raise_for_status()

    def rest(self, method: str, table: str, params: dict, body=None) -> list:
        r = requests.request(method, f"{self.url}/rest/v1/{table}", headers={**self.h, "Prefer": "return=representation"},
                             params=params, json=body, timeout=30)
        if r.status_code >= 300:
            sys.exit(f"{method} {table} failed: {r.status_code} {r.text}")
        return r.json() if r.text else []


def transfer(a: Admin, src_email: str, dst_id: str) -> None:
    src = a.find_user(src_email)
    if not src:
        sys.exit(f"No Snag account for {src_email}")
    src_id = src["id"]
    src_searches = a.rest("GET", "searches", {"select": "id", "user_id": f"eq.{src_id}"})
    if not src_searches:
        print(f"{src_email} has no searches to move; keeping the preloaded ones.")
    else:
        a.rest("DELETE", "searches", {"user_id": f"eq.{dst_id}"})  # drop the fresh defaults
        a.rest("PATCH", "searches", {"user_id": f"eq.{src_id}"}, {"user_id": dst_id})
        a.rest("PATCH", "actions", {"user_id": f"eq.{src_id}"}, {"user_id": dst_id})
        print(f"Moved {len(src_searches)} searches (with their deals, saves and buys).")
    st = a.rest("GET", "settings", {"select": "*", "user_id": f"eq.{src_id}"})
    if st:
        keep = {k: st[0][k] for k in ("resale_platform", "fee_pct", "shipping_estimates", "alert_threshold",
                                       "quiet_hours", "timezone")}
        a.rest("PATCH", "settings", {"user_id": f"eq.{dst_id}"}, keep)
        print("Copied settings.")
    # The previous owner keeps their account, now with the preloaded searches again, so the app still works for them.
    templates = a.rest("GET", "search_templates", {"select": "*", "order": "id"})
    rows = [{k: t[k] for k in ("label", "brand", "keywords", "exclude_keywords", "size", "category", "max_price", "min_profit")}
            | {"user_id": src_id} for t in templates]
    if rows and src_searches:
        a.rest("POST", "searches", {}, rows)
        print(f"{src_email} got fresh copies of the preloaded searches.")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("email", nargs="?")
    p.add_argument("--transfer-from", metavar="EMAIL", help="move this account's searches + settings to the new user")
    p.add_argument("--reset-password", metavar="EMAIL", help="give an existing user a new password")
    p.add_argument("--delete", metavar="EMAIL", help="delete a user and all their data")
    args = p.parse_args()
    a = Admin()

    if args.reset_password:
        u = a.find_user(args.reset_password) or sys.exit(f"No Snag account for {args.reset_password}")
        pw = make_password()
        a.set_password(u["id"], pw)
        print(f"\nNew password for {args.reset_password}:\n\n    {pw}\n")
        return
    if args.delete:
        u = a.find_user(args.delete) or sys.exit(f"No Snag account for {args.delete}")
        a.delete_user(u["id"])
        print(f"Deleted {args.delete} and everything that belonged to them.")
        return
    if not args.email:
        p.error("give an email")

    email = args.email.strip()
    existing = a.find_user(email)
    pw = make_password()
    if existing:
        print(f"{email} already has an account; setting a fresh password instead.")
        user_id = existing["id"]
        a.set_password(user_id, pw)
    else:
        user_id = a.create_user(email, pw)["id"]
        n = len(a.rest("GET", "searches", {"select": "id", "user_id": f"eq.{user_id}"}))
        has_settings = bool(a.rest("GET", "settings", {"select": "user_id", "user_id": f"eq.{user_id}"}))
        if not has_settings:
            a.rest("POST", "settings", {}, {"user_id": user_id})
        # Don't wake a new user at 3am on day one: alerts pause 11pm-8am (their phone's time zone, picked up
        # when the app opens) and anything good overnight arrives as one morning summary. Changeable in Settings.
        a.rest("PATCH", "settings", {"user_id": f"eq.{user_id}"}, {"quiet_hours": {"start": "23:00", "end": "08:00"}})
        print(f"Created {email} with default settings (quiet 11pm-8am) and {n} preloaded searches.")

    if args.transfer_from:
        transfer(a, args.transfer_from, user_id)
    else:
        kick_off_scan()

    print(f"""
Send them this (by text or in person):

    Open {a.app_url or 'the Snag link'} in Safari on your iPhone,
    tap Share, then Add to Home Screen. Open Snag from your Home Screen and sign in:

    Email:     {email}
    Password:  {pw}

    Then go to Settings and tap Enable notifications.
""")


def kick_off_scan() -> None:
    """A brand-new account has searches but no deals until the next hourly scan. Start one now so the
    first open isn't an empty feed (one extra scan; identical queries are fetched once per run)."""
    import shutil
    import subprocess
    gh = shutil.which("gh") or str(Path.home() / ".local/bin/gh")
    try:
        subprocess.run([gh, "workflow", "run", "hourly.yml"], cwd=envfile.ROOT, check=True, capture_output=True, timeout=30)
        print("Started a scan on GitHub so their Deals screen fills within a couple of minutes.")
    except Exception:  # noqa: BLE001 - optional nicety
        print("(Their first deals arrive with the next hourly scan.)")


if __name__ == "__main__":
    main()
