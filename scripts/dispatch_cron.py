"""Backup scheduler: Supabase's pg_cron asks GitHub to run the hourly scan at :23 past every hour.

GitHub's own cron for this repo fires rarely (1 run in the first 12 hourly slots on 2026-12-17), so the
database, which is awake anyway, triggers the workflow through GitHub's API with a fine-grained token that
can only start Actions in this one repository. Both triggers pass --min-gap 40, so whichever comes second
in an hour skips. $0: pg_cron, pg_net and Vault are on Supabase's free plan.

    .venv/bin/python scripts/dispatch_cron.py install   # needs GH_DISPATCH_TOKEN in .env
    .venv/bin/python scripts/dispatch_cron.py check     # can the token start runs? changes nothing
    .venv/bin/python scripts/dispatch_cron.py status    # the job, and GitHub's last few answers
    .venv/bin/python scripts/dispatch_cron.py remove
"""
import json
import sys

import requests

import envfile

REPO = "ismithard/snag"
JOB = "snag-hourly-dispatch"
SECRET = "gh_dispatch_token"


def sql(e: dict, query: str):
    r = requests.post(
        f"https://api.supabase.com/v1/projects/{e['SUPABASE_PROJECT_REF']}/database/query",
        headers={"Authorization": "Bearer " + e["SUPABASE_ACCESS_TOKEN"]},
        json={"query": query},
        timeout=60,
    )
    if not r.ok:
        sys.exit(f"SQL failed: {r.status_code} {r.text[:300]}")
    return r.json()


def lit(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def check_token(token: str) -> None:
    """Fail early, before storing anything, if the token can't start the workflow.

    Reading isn't enough: any token can read a public repo. So ask for a run on a branch that doesn't
    exist. GitHub answers 422 if the token may start runs, 403 or 404 if it may not; nothing runs."""
    r = requests.post(
        f"https://api.github.com/repos/{REPO}/actions/workflows/tests.yml/dispatches",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
        json={"ref": "no-such-branch-token-check"},
        timeout=20,
    )
    if r.status_code != 422:
        sys.exit(f"GitHub refused the token ({r.status_code}). It needs access to {REPO} with Actions: Read and write.")


def install(e: dict) -> None:
    token = e.get("GH_DISPATCH_TOKEN", "").strip()
    if not token:
        sys.exit("GH_DISPATCH_TOKEN isn't in .env yet (see HUMAN_TODO.md).")
    check_token(token)
    sql(e, "create extension if not exists pg_cron; create extension if not exists pg_net;")
    # Keep the token in Vault (encrypted at rest), replacing an older one.
    sql(e, f"delete from vault.secrets where name = {lit(SECRET)}; select vault.create_secret({lit(token)}, {lit(SECRET)});")
    body = json.dumps({"ref": "main", "inputs": {"args": "--min-gap 40"}})
    command = f"""
      select net.http_post(
        url := 'https://api.github.com/repos/{REPO}/actions/workflows/hourly.yml/dispatches',
        body := {lit(body)}::jsonb,
        headers := jsonb_build_object(
          'Authorization', 'Bearer ' || (select decrypted_secret from vault.decrypted_secrets where name = {lit(SECRET)}),
          'Accept', 'application/vnd.github+json',
          'X-GitHub-Api-Version', '2022-11-28',
          'User-Agent', 'snag-pg-cron'),
        timeout_milliseconds := 10000)"""
    sql(e, f"select cron.unschedule({lit(JOB)}) where exists (select 1 from cron.job where jobname = {lit(JOB)});")
    sql(e, f"select cron.schedule({lit(JOB)}, '23 * * * *', {lit(command)});")
    print(f"installed: pg_cron job {JOB!r} dispatches hourly.yml at :23 every hour")


def status(e: dict) -> None:
    print(json.dumps(sql(e, f"select jobname, schedule, active from cron.job where jobname = {lit(JOB)}"), indent=1))
    print(json.dumps(sql(e, f"""
      select d.start_time, d.status, d.return_message from cron.job_run_details d
      join cron.job j on j.jobid = d.jobid where j.jobname = {lit(JOB)} order by d.start_time desc limit 5"""), indent=1, default=str))
    # GitHub answers 204 to a dispatch it accepted.
    print(json.dumps(sql(e, "select created, status_code, left(content, 160) as content from net._http_response order by created desc limit 5"),
                     indent=1, default=str))


def remove(e: dict) -> None:
    sql(e, f"select cron.unschedule({lit(JOB)}) where exists (select 1 from cron.job where jobname = {lit(JOB)});")
    sql(e, f"delete from vault.secrets where name = {lit(SECRET)};")
    print("removed the dispatcher and its token")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    {"install": install, "check": lambda e: (check_token(e.get("GH_DISPATCH_TOKEN", "").strip()), print("token OK")), "status": status, "remove": remove}.get(cmd, lambda _: sys.exit(__doc__))(envfile.load())
