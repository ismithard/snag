"""Build + deploy the PWA to Vercel (production) using VERCEL_TOKEN from .env.

First run links/creates the Vercel project "snag" and pushes env vars. Prints the production URL.
Usage: make deploy
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys

import envfile

WEB = envfile.ROOT / "web"


def vercel(*args: str, input_text: str | None = None, check: bool = True) -> str:
    env = envfile.load()
    cmd = ["npx", "--yes", "vercel@latest", *args, "--token", env["VERCEL_TOKEN"], "--yes"]
    p = subprocess.run(cmd, cwd=WEB, input=input_text, capture_output=True, text=True,
                       env={**os.environ, "VERCEL_TELEMETRY_DISABLED": "1"})
    if check and p.returncode != 0:
        safe = (p.stderr + p.stdout).replace(env["VERCEL_TOKEN"], "***")
        sys.exit(f"vercel {' '.join(args)} failed:\n{safe[-2000:]}")
    return p.stdout + p.stderr


def main() -> None:
    env = envfile.load()
    if not env.get("VERCEL_TOKEN"):
        sys.exit("VERCEL_TOKEN missing from .env")
    if not (WEB / ".vercel" / "project.json").exists():
        print(vercel("link", "--project", "snag"))

    wanted = {
        "VITE_SUPABASE_URL": env["SUPABASE_URL"],
        "VITE_SUPABASE_ANON_KEY": env["SUPABASE_ANON_KEY"],
        "VITE_VAPID_PUBLIC_KEY": env["VAPID_PUBLIC_KEY"],
        "SUPABASE_URL": env["SUPABASE_URL"],
        "SUPABASE_ANON_KEY": env["SUPABASE_ANON_KEY"],
        "SUPABASE_SERVICE_ROLE_KEY": env["SUPABASE_SERVICE_ROLE_KEY"],
        "VAPID_PUBLIC_KEY": env["VAPID_PUBLIC_KEY"],
        "VAPID_PRIVATE_KEY": env["VAPID_PRIVATE_KEY"],
        "VAPID_SUBJECT": env.get("VAPID_SUBJECT", ""),
    }
    for k, v in wanted.items():
        if not v:
            continue
        kind = "config" if k.startswith("VITE_") else "secret"  # VITE_ values ship in the page anyway
        vercel("env", "add", k, "--environment", "production", "--type", kind, "--value", v, "--force")
        print("env set:", k)

    out = vercel("deploy", "--prod")
    urls = re.findall(r"https://[a-z0-9.-]+\.vercel\.app", out)
    project = json.loads((WEB / ".vercel" / "project.json").read_text())
    print("deploy output tail:\n", out[-600:].replace(env["VERCEL_TOKEN"], "***"))
    print("project:", project.get("projectId"), "urls:", sorted(set(urls)))


if __name__ == "__main__":
    main()
