"""Create (or find) the Supabase project via the Management API and write its keys to .env.

Usage: .venv/bin/python scripts/bootstrap_supabase.py
Needs SUPABASE_ACCESS_TOKEN in .env. Idempotent.
"""
from __future__ import annotations

import secrets
import sys
import time

import requests

import envfile

API = "https://api.supabase.com/v1"
PROJECT_NAME = "snag"
REGION = "us-east-1"


def main() -> None:
    env = envfile.load()
    token = env.get("SUPABASE_ACCESS_TOKEN")
    if not token:
        sys.exit("SUPABASE_ACCESS_TOKEN missing from .env")
    h = {"Authorization": f"Bearer {token}"}

    projects = requests.get(f"{API}/projects", headers=h, timeout=30).json()
    proj = next((p for p in projects if p["name"] == PROJECT_NAME), None)
    if not proj:
        orgs = requests.get(f"{API}/organizations", headers=h, timeout=30).json()
        if not orgs:
            sys.exit("No Supabase organization found; create one in the dashboard.")
        db_pass = env.get("SUPABASE_DB_PASSWORD") or secrets.token_urlsafe(24)
        envfile.set_values({"SUPABASE_DB_PASSWORD": db_pass})
        body = {
            "name": PROJECT_NAME,
            "organization_id": orgs[0]["id"],
            "db_pass": db_pass,
            "region": REGION,
        }
        r = requests.post(f"{API}/projects", headers=h, json=body, timeout=60)
        if r.status_code >= 300:
            sys.exit(f"create failed {r.status_code}: {r.text}")
        proj = r.json()
        print("created project", proj["id"])

    ref = proj["id"]
    for _ in range(90):
        p = requests.get(f"{API}/projects/{ref}", headers=h, timeout=30).json()
        status = p.get("status")
        if status == "ACTIVE_HEALTHY":
            break
        print("waiting, status =", status)
        time.sleep(10)
    else:
        sys.exit("project never became healthy")

    keys = requests.get(f"{API}/projects/{ref}/api-keys?reveal=true", headers=h, timeout=30).json()
    by_name = {k["name"]: k["api_key"] for k in keys if k.get("api_key")}
    envfile.set_values(
        {
            "SUPABASE_PROJECT_REF": ref,
            "SUPABASE_URL": f"https://{ref}.supabase.co",
            "SUPABASE_ANON_KEY": by_name["anon"],
            "SUPABASE_SERVICE_ROLE_KEY": by_name["service_role"],
        }
    )
    print("ok: project", ref, "keys written to .env")


if __name__ == "__main__":
    main()
