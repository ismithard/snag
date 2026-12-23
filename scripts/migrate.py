"""Apply supabase/migrations/*.sql and seed.sql to the hosted project via the Management API.

Tracks applied files in public._snag_migrations so reruns are no-ops. Usage: make migrate
"""
from __future__ import annotations

import sys
from pathlib import Path

import requests

import envfile

ROOT = envfile.ROOT


def query(ref: str, token: str, sql: str):
    r = requests.post(
        f"https://api.supabase.com/v1/projects/{ref}/database/query",
        headers={"Authorization": f"Bearer {token}"},
        json={"query": sql},
        timeout=120,
    )
    if r.status_code >= 300:
        raise RuntimeError(f"{r.status_code}: {r.text}")
    return r.json()


def main() -> None:
    env = envfile.load()
    ref, token = env.get("SUPABASE_PROJECT_REF"), env.get("SUPABASE_ACCESS_TOKEN")
    if not (ref and token):
        sys.exit("Need SUPABASE_PROJECT_REF and SUPABASE_ACCESS_TOKEN (run bootstrap_supabase.py first)")
    query(ref, token, "create table if not exists public._snag_migrations (name text primary key, applied_at timestamptz default now()); alter table public._snag_migrations enable row level security;")
    done = {row["name"] for row in query(ref, token, "select name from public._snag_migrations")}
    files = sorted((ROOT / "supabase" / "migrations").glob("*.sql"))
    for f in files:
        if f.name in done:
            continue
        print("applying", f.name)
        query(ref, token, f.read_text())
        query(ref, token, f"insert into public._snag_migrations(name) values ('{f.name}')")
    print("seeding")
    query(ref, token, (ROOT / "supabase" / "seed.sql").read_text())
    print("ok")


if __name__ == "__main__":
    main()
