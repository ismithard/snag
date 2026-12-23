"""Copy the job's secrets from .env into GitHub Actions secrets (values go over stdin, never argv)."""
import subprocess

import envfile
from dispatch_cron import REPO

KEYS = ["SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "EBAY_CLIENT_ID", "EBAY_CLIENT_SECRET", "GEMINI_API_KEY",
        "GROQ_API_KEY", "VAPID_PUBLIC_KEY", "VAPID_PRIVATE_KEY", "VAPID_SUBJECT"]

env = envfile.load()
for k in KEYS:
    v = env.get(k)
    if not v:
        print("skip (empty):", k)
        continue
    subprocess.run(["gh", "secret", "set", k, "-R", REPO], input=v, text=True, check=True, cwd=envfile.ROOT)
    print("set:", k)
