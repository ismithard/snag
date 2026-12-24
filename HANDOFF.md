# Handoff (updated 2026-12-23)

Start a new session by reading this, then `PROGRESS.md`, `HUMAN_TODO.md` and the tail of `DECISIONS.md`.
`CLAUDE.md` is the original brief. Deadline: installed on the friend's iPhone by Dec 24, 2026.

## State
- **Live app:** https://snag-tau.vercel.app (Vite/React PWA on Vercel). Supabase project `snag`. Public repo
  `ismithard/snag`, workflow `hourly.yml` (see open item B).
- **Scheduling works now.** The backup trigger (Supabase pg_cron → GitHub workflow_dispatch at :23, token in Vault)
  fired at 11:23, 12:23 and 13:23 UTC on 2026-12-18. All three runs were green, which closes milestone 9. GitHub's own cron
  (`23 * * * *`) still exists, and both triggers pass `--min-gap 40` so only one scan runs an hour. The token expires on
  the date Ieuan picked.
- **Sites:** eBay live since 2026-12-18 (the developer account is on Ieuan's TAMU address, the one exception to
  "Gmail for everything"). Poshmark live. Depop is blocked (403) and stays off: don't try to get around its bot
  protection.
- **Working:** scoring, Gemini photo check (50/day cap), web push (confirmed on Ieuan's iPhone; the 11:23 run sent 5
  and the 12:23 run sent 3), add_user, gift card (`gift/snag-gift-card.pdf`).
- **Users:** Ieuan (owner, alert threshold 65) and Heather (added 2026-12-18 via `scripts/add_user.py`, threshold 70,
  quiet hours 11pm-8am). Her password was given to Ieuan in chat and isn't stored anywhere. To issue a new one, use `--reset-password`.
  Eloise (added 2026-12-22, alert threshold 70, quiet hours 11pm-8am; password chosen by
  Ieuan and not stored anywhere): 46 searches of her own, see open item A. She buys in the UK and the US and sells
  in the US.
- **Tests:** `make test` runs 301 pytest and 25 vitest, all passing.

## Done on 2026-12-18 (details in DECISIONS.md)
- eBay go-live. Fake-deal filters added: brand look-alikes ("Carhartt Style"), Stone Island Junior, coat liners
  sold alone, Paolo Gucci.
- Scoring: 40% discount (full marks at 70% off) + 20% dollar profit (full marks at $75) + 25% signals + 15% photo
  check. eBay's Best Offer switch is no longer a signal (`best_offer`, 0 points). Item comps match the listing's
  gender (by title) and condition (eBay filter). Search-wide eBay comps use used items only (clothing).
  `scripts/rescore.py [--apply]` re-scores stored rows after any weight change.
- Item comps: 20 per run. New listings beyond that are held back instead of stored at the search-wide median.
- Photo-check rejects are remembered in `rejected_listings` (service role only, pruned after 21 days).
- Non-clothing searches: Type "Other (not clothing)" (`category = 'other'`). eBay is scoped to the query's dominant
  category plus the Brand aspect values matching the brand (`ebay._scope`), and clothing-only rules are skipped.
  Heather's Wildflower phone-case search was moved to it. It finds genuine listings but can't clear her $10 minimum
  profit at a $15 max (resale is about $19): that's down to her settings, not a bug.

## Open items, in priority order

A. **Eloise's brands and the eBay UK tab: done 2026-12-24.** 46 searches (18 + 28 new brand searches), and
   `settings.uk_buying` is on for her only. Details in DECISIONS.md. Still to watch:
   - The first scans have a backlog of new listings: 40 item comps a run, users taking turns. Look for
     `held for a later run` going down.
   - Fake deals in her designer searches (accessories, wash bags, charms). Add title patterns to `NON_APPAREL_PATTERNS`.
   - Run time and eBay calls: about 4,400 of 5,000 a day by estimate. Check before adding more searches.
   - To turn UK buying on for someone else: `update settings set uk_buying = true where user_id = ...`.

B. **Public repo: created 2026-12-23, one step left.** The code is at `ismithard/snag` (public, fresh history).
   The old private repo `ismithard/snag-deal-finder` is git remote `archive`. Never push its history to `origin`.
   - **Left:** Ieuan adds `snag` to the scheduler token (HUMAN_TODO.md F). Then: enable `hourly.yml`
     and `sold-watch.yml` in `snag` (off for now so nothing scans twice), run `scripts/dispatch_cron.py install`,
     disable both in the archive (`gh workflow disable <file> -R ismithard/snag-deal-finder`), and check for 204s and
     a green :23 run in `snag`.
   - **Also missing in `snag`: `VAPID_PUBLIC_KEY` and `VAPID_PRIVATE_KEY`.** They aren't in `.env`: the only copies are
     the archive's Actions secrets and Vercel, and neither can be read back. Without them scans run but send no
     alerts, so don't switch over until they're set. Ask Ieuan: copy them with a one-off encrypted job in the archive
     repo, or make a new pair (then everyone has to turn notifications on again).
   - **Until then** the archive does the :23 scans. After changing job code, copy it there:
     `scripts/sync_archive.sh`.
   - Everything pushed here is public, Actions logs included: first names only, no emails.
   - GitHub turns off scheduled workflows in public repos after 60 days with no commits. The pg_cron dispatcher
     doesn't depend on that schedule.

Done 2026-12-18/19: the item-comp backlog fix (drops remembered in `rejected_listings` as 'below min profit' with
their price; held count went 50 → 33 → 16 → 0 by the 17:23 UTC run and item-comp calls fell from ~20 to 4-8 a run)
and the "inner lining" / "lining zip in" liner rule. Also: four more design skills, and a quieter, more mature
visual pass on the web app (deployed, screenshots retaken).

0. **Pricing accuracy (2026-12-21, commit after 1cbd601):** brand/category-aware comps, a comp range with no alerts
   for deals that lose money at the low end, and the sold watch (`job/watch.py`, daily workflow `sold-watch.yml`)
   that learns each search's sold factor. Check the first sold-watch run (~09:41 UTC) and, from ~Dec 31,
   `make eval-pricing`. Pricing changes should improve those numbers, not just look right.
1. **Watch fake deals in eBay results** (`gh run list --workflow hourly.yml`, then `gh run view <id> --log`). Look at
   `item comp`, `similar comp` and `dropping` lines. The two 2026-12-17 fixes (stem-matched "belted" items,
   similar-listing raise cap) still need a run that exercises them.
2. **Handover at Christmas:** `make add-user EMAIL=<friend>` (add `TRANSFER_FROM=` to move Ieuan's searches). Give the
   friend the gift card. Re-take iPhone screenshots if the UI changed (the search editor now has the Other type).

## How to work here
- Job: `.venv/bin/python -m job.run [--dry-run] [--site ebay|ebay_uk|poshmark] [--search <label>] [--no-ai] [--min-gap N]`
- SQL: `.venv/bin/python scripts/sql.py "<sql>"`
- Sold watch: `make watch` (or `.venv/bin/python -m job.watch --dry-run`); pricing report: `make eval-pricing [LIVE=1]`
- Migrations: `.venv/bin/python scripts/migrate.py` (also re-runs seed.sql, which is idempotent)
- Scheduler: `.venv/bin/python scripts/dispatch_cron.py status` (expect 204s at :23)
- Re-score stored deals: `.venv/bin/python scripts/rescore.py` (preview), then `--apply`
- Deploy the web app: `.venv/bin/python scripts/deploy_web.py`
- Screenshots: run `npx vite preview --port 4174 --strictPort` in `web/`, then
  `node web/scripts/screenshots.mjs http://localhost:4174`. Stop the preview server when done.
- Before deploying, check for iCloud duplicate files (they break Vercel):
  `find . -name "* 2.*" -not -path "./web/node_modules/*" -not -path "./.venv/*"`
- To force search-wide comps to refresh: `update comps set computed_at = now() - interval '2 days' ...`
- Design skills (`.claude/skills/`): frontend-design, impeccable (audit/critique), ui-ux-pro-max (UX rules and checklist;
  ignore its palette), web-design-guidelines (Vercel review checklist), design-taste-frontend and taste-copywriting.
  `web/DESIGN.md` wins over all of them.
- Commit after each change. Messages end with the `Co-Authored-By:` line for the model you're running as.
  Use the repo-local git email, never the TAMU address.

## Don'ts (learned the hard way)
- Never `source .env`: it isn't shell-safe and prints token fragments. Use `job.run.load_dotenv()` or
  `scripts/envfile.py`.
- Never commit secrets or user passwords.
- Never use `vercel build --prebuilt` to dodge a deploy block.
- Don't edit `job/.state/backoff.json` by hand: entries expire on their own.
- Politeness: at most one scan per search per site per hour. The scheduler now runs at :23, so check
  `gh run list` before starting a run by hand, and prefer `--dry-run --site ebay` (official API) when testing.
- Ask Ieuan before anything outward-facing or hard to undo: installing launchd,
  storing his tokens anywhere new, changing another user's settings. 
- Every scoring or filter change needs a unit test. Fake-deal alerts are the costliest bug: kids' sizes, parts
  sold alone, look-alikes and over-priced comps have each slipped through once.
- eBay's Department aspect filter does nothing at the top clothing category (11450); gender is matched by title.
