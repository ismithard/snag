"""Configure Supabase Auth for the PWA: invite-only, email + password sign-in.

Usage: make auth [SITE_URL=https://snag-xxx.vercel.app]
Also creates the owner account (OWNER_EMAIL) if it doesn't exist yet.
"""
from __future__ import annotations

import sys

import requests

import envfile


def ensure_owner_password(env: dict) -> str:
    from passwords import make_password
    pw = env.get("OWNER_PASSWORD")
    if not pw:
        pw = make_password()
        envfile.set_values({"OWNER_PASSWORD": pw})
    return pw


def main() -> None:
    env = envfile.load()
    ref, token = env.get("SUPABASE_PROJECT_REF"), env.get("SUPABASE_ACCESS_TOKEN")
    if not (ref and token):
        sys.exit("run bootstrap_supabase.py first")
    site_url = (sys.argv[1] if len(sys.argv) > 1 else env.get("SITE_URL")) or "http://localhost:5173"
    body = {
        "disable_signup": True,
        "external_email_enabled": True,
        "site_url": site_url,
        "uri_allow_list": f"{site_url}/**,http://localhost:5173/**",
        "password_min_length": 8,
    }
    r = requests.patch(
        f"https://api.supabase.com/v1/projects/{ref}/config/auth",
        headers={"Authorization": f"Bearer {token}"},
        json=body,
        timeout=60,
    )
    if r.status_code >= 300:
        sys.exit(f"auth config failed {r.status_code}: {r.text}")
    print("auth configured, site_url =", site_url)

    owner = env.get("OWNER_EMAIL")
    if owner:
        url, key = env["SUPABASE_URL"], env["SUPABASE_SERVICE_ROLE_KEY"]
        h = {"apikey": key, "Authorization": f"Bearer {key}"}
        r = requests.post(f"{url}/auth/v1/admin/users", headers=h, json={"email": owner, "email_confirm": True, "password": ensure_owner_password(env)}, timeout=30)
        if r.status_code < 300:
            print("owner account created")
        elif "already" in r.text.lower() or r.status_code == 422:
            print("owner account already exists")
        else:
            sys.exit(f"owner create failed {r.status_code}: {r.text}")


if __name__ == "__main__":
    main()
