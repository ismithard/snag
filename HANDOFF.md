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
  Ieuan and not stored anywhere): 18 searches of her own, see open item A. She buys in the UK and the US and sells
  in the US.
- **Tests:** `make test` runs 253 pytest and 21 vitest, all passing.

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

A. **Eloise: add brands, then an eBay UK tab (asked for 2026-12-23; do it right after B; no open questions).**
   - **Where things stand.** She has 18 searches, all scanning US sites for now. Ralph Lauren: cable-knit sweaters,
     wool coats, leather belts. Barbour: wax jackets, quilted jackets. Prada: nylon bags, leather handbags,
     clutches, belts, sunglasses. Jaeger: coats, sweaters. Saint Laurent: clutches, bags, belts, belt buckles,
     sunglasses, plus a "YSL vintage clutch" search (brand `YSL`).
     - Max price and minimum profit were set from used eBay US prices (about half the median).
     - She can edit them in the app.
     - There are no sizes.
   - **Step 1: add these brands.** Ieuan approved them. Do **not** add Louis Vuitton, Chanel or Hermès.
     - British heritage: Burberry, Mulberry, Aquascutum, Belstaff, Pringle of Scotland, Vivienne Westwood.
     - Coats and knitwear: Max Mara, Brora, Johnstons of Elgin, Loro Piana.
     - Luxury bags, belts and sunglasses: Gucci, Celine, Fendi, Dior, Miu Miu, Chloé, Bottega Veneta,
       Ferragamo, Loewe.
     - Pick 1-2 item types per brand, each one that brand is known for. Examples: Mulberry bags, Max Mara coats,
       Pringle or Brora knitwear, Belstaff wax jackets, Ferragamo belts, Celine or Dior sunglasses, Fendi
       baguettes.
     - How to add them: use `Admin.rest` from `scripts/add_user.py`. Her user id comes from
       `Admin().find_user(email)`.
     - Set prices the same way as her existing searches. Pull used eBay US listings (filter
       `priceCurrency:USD,itemLocationCountry:US,buyingOptions:{FIXED_PRICE},conditions:{USED}`, category 11450).
       Set the max to about half the median and the minimum profit to $10-80, scaled to the price.
     - Exclude words are matched against the title **and the first 500 characters of the description**. Use only
       words that won't appear in a normal description. "wallet", "cosmetic" ("cosmetic scuffs") and "gift"
       wrongly drop good listings. Copy the exclude lists on her Prada and Saint Laurent searches.
     - Then dry-run each brand: `--dry-run --site ebay --no-ai --search <brand>`. Junk seen so far: beauty-counter
       freebie pouches, glasses cases, dust bags, garment bags, "Devil Wears Prada" merch, "Agatha Ruiz de la
       Prada", and vintage pieces titled only "YSL".
   - **Step 2: add eBay UK as a third source, in its own tab.** Ieuan decided this on 2026-12-23.
     - **The setup.** She buys in the UK and sells in the US. Leave international shipping and import costs out of the
       maths.
     - **Feed: three tabs, one per source: UK eBay | US eBay | Poshmark.** Poshmark stays exactly as it is.
       - The tabs split the existing Deals feed by `site`. They sit beside the search chips, not in place of them.
       - Show the tabs only to users with UK buying on. Ieuan and Heather keep today's feed.
       - Follow `web/DESIGN.md`: a segmented control, not a new bottom-tab bar.
     - **Fetching.**
       - For her searches only, also fetch **eBay UK**: header `X-EBAY-C-MARKETPLACE-ID: EBAY_GB`, filter
         `itemLocationCountry:GB`, prices in GBP. This works with our keyset; it was tested on 2026-12-22.
       - Don't use EBAY_US with `itemLocationCountry:GB`. It only returns items that ship abroad: 78 vs 3,315 results
         for "Jaeger camel coat".
       - US eBay and Poshmark keep running for her as they do now.
       - Today `ebay.parse_item` drops anything not priced in USD, and `_api_get` hard-codes EBAY_US. Pass the
         marketplace through.
       - Store UK listings as their own site. A new site value such as `ebay_uk` keeps dedupe, the
         `(site, site_listing_id)` uniqueness, badges and the tabs simple. It needs a migration if `site` is
         constrained or an enum.
       - eBay requests are fast (0.5s spacing), so the extra fetch costs far less time than Poshmark. Still check the
         Actions minutes after shipping.
     - **Pricing UK listings.**
       - The resale estimate, comps, range, sold factor and sold watch all stay on **eBay US**, because that's where
         she sells.
       - Price the UK listing against the same US comp the search already has.
       - Never blend UK asking prices into comps. UK prices are much lower: used Barbour wax jackets ask about $250 in
         the US and about £105 in the UK. That gap is the deal.
       - Convert GBP to USD with a free, keyless daily rate (e.g. the ECB rates via frankfurter.app). Cache it once
         per run or day, with a fallback constant in `config.py`.
       - Store the original price and currency, so the feed shows "£45 (≈ $57)".
       - Buy-side shipping is UK domestic postage to her: the listing's own GBP shipping cost if given, else a small
         UK estimate in config (about £4-8, converted).
       - Sell-side costs stay as they are: US shipping estimate by category plus her fee %. 
       - Her max price and minimum profit stay in **USD**, and the UK price is compared after conversion. Log this
         in DECISIONS.md.
     - **Filters and AI work the same.**
       - "Jumper" now counts as a sweater everywhere the code lists garment words (done 2026-12-23, with tests):
         the item-kind regex, the bundle, part-sold-alone and pet-clothing filters, and the item-comp word list.
         The search *keywords* still say "sweater". eBay UK titles mostly say "jumper", so her UK fetch for sweater
         searches should also search "jumper", e.g. `(sweater, jumper)` OR syntax or a UK keyword swap.
       - Push text should show £ and $.
     - **Tests.** Every scoring or filter change needs a unit test: GBP parsing, conversion, UK shipping, the profit
       maths and site separation. Then dry-run `--site ebay_uk` (or whatever the flag becomes) on her searches
       before it goes live.

B. **Public repo: created 2026-12-23, one step left.** The code is at `ismithard/snag` (public, fresh history).
   The old private repo `ismithard/snag-deal-finder` is git remote `archive`. Never push its history to `origin`.
   - **Left:** Ieuan adds `snag` to the scheduler token (HUMAN_TODO.md F). Then: enable `hourly.yml`
     and `sold-watch.yml` in `snag` (off for now so nothing scans twice), run `scripts/dispatch_cron.py install`,
     disable both in the archive (`gh workflow disable <file> -R ismithard/snag-deal-finder`), and check for 204s and
     a green :23 run in `snag`.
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
- Job: `.venv/bin/python -m job.run [--dry-run] [--site ebay|poshmark] [--search <label>] [--no-ai] [--min-gap N]`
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
  storing his tokens anywhere new, changing another user's settings. Exception: Ieuan asked for open item A, which
  changes Eloise's searches and settings.
- Every scoring or filter change needs a unit test. Fake-deal alerts are the costliest bug: kids' sizes, parts
  sold alone, look-alikes and over-priced comps have each slipped through once.
- eBay's Department aspect filter does nothing at the top clothing category (11450); gender is matched by title.
