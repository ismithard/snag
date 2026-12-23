"""Run ad-hoc SQL against the hosted project: .venv/bin/python scripts/sql.py "select 1" """
import json
import sys

import requests

import envfile

e = envfile.load()
r = requests.post(
    f"https://api.supabase.com/v1/projects/{e['SUPABASE_PROJECT_REF']}/database/query",
    headers={"Authorization": "Bearer " + e["SUPABASE_ACCESS_TOKEN"]},
    json={"query": sys.argv[1]},
    timeout=120,
)
print(json.dumps(r.json(), indent=1, default=str) if r.ok else f"{r.status_code} {r.text}")
