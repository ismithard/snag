# Deal Finder — Build Brief for Claude Code

You are building a complete, working app from scratch, autonomously. The owner (Ieuan) is **hands-off**.
It is a Christmas present for his friend, a clothing reseller. Hard deadline: **installed on the friend's iPhone by Dec 24, 2026.**

## Operating rules (read first, follow always)
1. **Do not stop to ask questions.** When something is ambiguous, pick the most sensible option, record it in `DECISIONS.md` (one line each: decision + why), and keep going.
2. **The only reason to stop** is a step only a human can do (creating an account, logging in through a browser, pasting a secret). When you hit one:
   - Finish all other work you can do without it first (use mocks/fixtures).
   - Add the step to `HUMAN_TODO.md` with exact click-by-click instructions and where to paste the result (e.g. `.env` key name).
   - Batch every human step into one message. Never drip them one at a time.
3. **Keep `PROGRESS.md` current**: milestone checklist, what's done, what's next, known issues. If the session restarts, read `PROGRESS.md`, `DECISIONS.md`, `HUMAN_TODO.md` and resume.
4. **$0/month is a hard constraint.** Only free tiers. If a service's free tier no longer exists, choose a free alternative and log it.
5. Verify before claiming done: run tests, run the pipeline in dry-run against real endpoints, load the PWA in a browser.
6. Commit to git after every milestone with a clear message. Never commit secrets (`.env` is gitignored; secrets go in GitHub Actions secrets / Vercel env vars).
7. Be polite to marketplaces: one request per saved search per site per hour, realistic User-Agent, backoff on 429/403, no login-walled scraping.

## What the app does
An iPhone PWA that, every hour, scans **eBay, Poshmark and Depop** for the friend's saved searches (brand + keywords + size + max price), scores each new listing for how good a flip it is, and sends a push notification for great deals. Everything else lands in a feed.

Working name: **Snag** (change freely; pick a clean icon and colour scheme — it's a gift, it should look polished).

## Architecture (all free)
| Piece | Choice |
|---|---|
| Scheduler | GitHub Actions cron, hourly (`0 * * * *`), Python 3.12 job |
| eBay | Official Browse API (`/buy/browse/v1/item_summary/search`), OAuth client-credentials token |
| Poshmark, Depop | The public JSON endpoints their own websites call. Discover current endpoints yourself (inspect their web search requests via curl / page source). Fall back to HTML parsing if JSON isn't available |
| DB + auth | Supabase free tier (Postgres + Auth magic link + RLS) |
| Frontend | PWA: Vite + React + TypeScript, deployed to Vercel (or Cloudflare Pages) free |
| Push | Web Push with VAPID keys (`pywebpush` in the job, service worker in the PWA). iOS 16.4+ supports it for home-screen web apps |
| AI check | A free-tier LLM API (Google Gemini Flash via AI Studio key preferred; Groq as fallback). Hard cap ~50 calls/day. If no free tier available, ship with AI disabled and rules only |

**Blocking fallback:** if Poshmark or Depop block GitHub Actions IPs (403/challenge pages), add a `launchd` job on Ieuan's Mac (macOS, Apple Silicon) that runs the same Python script hourly, and document it. eBay can stay on GitHub Actions.

## Design quality — it must not look AI-generated
This is a gift; it should feel like a real, designed product, not a Claude default.
- **Install design skills in Milestone 1** into `.claude/skills/` of this repo (read each SKILL.md before using it — treat as third-party code):
  - Anthropic frontend-design: `npx skills add https://github.com/anthropics/skills --skill frontend-design` (or copy `skills/frontend-design/` from github.com/anthropics/skills).
  - Impeccable: github.com/pbakaus/impeccable — follow its README to install for Claude Code.
  If an install fails, fetch the SKILL.md manually and place it in `.claude/skills/<name>/`. Log what was installed in DECISIONS.md.
- **Before writing any UI (Milestone 8)**: use frontend-design to pick one committed aesthetic direction for a reseller/deal-hunting tool (think trading terminal meets thrift-store tag, or similar — your call), then write `web/DESIGN.md` (palette, type pairing, spacing scale, radius, motion, iconography) and stick to it.
- **Blocklist** (never ship these): Inter/Roboto/Arial/system-font-only typography; purple/indigo/pink gradients; emoji as icons; five-tab bar with floating action button; screens that are just stacks of white rounded cards; "Welcome back, …" headers; glassmorphism for its own sake; generic hero illustrations; placeholder lorem/fake stats; identical shadows and radii on everything.
- Use a real icon set (e.g. Phosphor or Lucide, used consistently) and self-hosted distinctive fonts.
- Design for iPhone first: safe areas, thumb reach, 44pt tap targets, dark mode that's designed (not inverted), fast feed scrolling, satisfying save/dismiss gestures.
- **Before Definition of done**: run `/impeccable audit` and `/impeccable critique` (or the skill's equivalent), fix everything rated important, and screenshot every screen at iPhone size (Playwright) into `web/screenshots/` so Ieuan can review without opening the app.

## Data model (Supabase)
- `searches` — id, user_id, label, brand, keywords, exclude_keywords, size, category, max_price, min_profit (default 10), active, created_at
- `listings` — id, site (ebay|poshmark|depop), site_listing_id (unique per site), search_id, title, description, price, shipping_cost (null = unknown), url, image_urls, seller_name, seller_rating, seller_sales_count, listed_at, first_seen_at, raw jsonb
- `comps` — search_id, median_active_price, sample_size, computed_at (refresh daily)
- `scores` — listing_id, comp_price, est_resale, est_profit, discount_pct, signal_score, ai_score, ai_reason, deal_score, scored_at
- `actions` — listing_id, user_id, action (saved|dismissed|bought), created_at
- `push_subscriptions` — user_id, endpoint, keys jsonb
- `settings` — user_id, resale_platform (default ebay), fee_pct (default 13), shipping_estimates jsonb, alert_threshold (default 70), quiet_hours
RLS: a user only sees their own rows. The job uses the service-role key.

## Scoring (best-judgment defaults; keep them in one config file)
- **Comp price** = median of similar active eBay listings for that search (same brand+keywords+size, Buy It Now, exclude outliers beyond 1.5×IQR) × **0.85** (active→sold proxy). Cached daily.
- **Shipping** (editable per category): accessories/belts $5, tops $8, bottoms $9, outerwear $12, shoes $15. Count buy-side (listing's shipping, else estimate) and sell-side.
- **Est. profit** = comp − price − buy shipping − sell shipping − fee_pct × comp.
- **Seller signals** (each adds points, cap 100): misspelled brand (fuzzy match, e.g. "Ralph Loren"), ≤3 photos, seller rating < 4.5 or < 10 sales, "OBO"/"make an offer"/"best offer" in text, listing age > 30 days, brand missing from title but present in description.
- **AI check** (only for the top candidates that pass filters, ≤50/day): send title, description, first image; return JSON {authenticity_confidence 0-1, condition, exact_model, red_flags, one_line_reason}.
- **Deal score (0-100)** = 0.60 × discount component (discount_pct mapped 0→0, ≥50% →100) + 0.25 × signal score + 0.15 × AI score (if AI unavailable, renormalise the other two).
- **Filters before scoring**: matches size, ≤ max_price, est_profit ≥ min_profit, not seen before.
- **Alert** when deal_score ≥ alert_threshold. Push body: price, est. profit, site, one-line reason.

## Hourly pipeline (`job/run.py`)
fetch (3 sites, per active search) → dedupe → normalise → filter → refresh comps if stale → score → AI on top N → write to DB → push alerts. Must support `--dry-run` (no writes, no pushes, prints results) and `--site` / `--search` flags. Each site fetcher is isolated: one site failing must not stop the others; log failures.

## PWA screens
1. **Feed** — cards sorted by deal score (photo, title, price, est. profit, site badge, score, AI reason). Swipe/tap: Save, Dismiss, Bought, Open listing.
2. **Searches** — list/add/edit/pause saved searches.
3. **Saved / Bought** — history.
4. **Settings** — resale platform & fee %, shipping estimates, alert threshold, quiet hours, enable notifications button (must be a user gesture for iOS), sign out.
Manifest with `display: standalone`, icons (incl. apple-touch-icon), offline shell via service worker. Sign-in: Supabase magic link. **During the build, Ieuan's own email is the only user** (he tests everything on his own iPhone). Build a script `scripts/add_user.py <email>` (also exposed as `make add-user EMAIL=...`) that invites a new user, creates their default `settings` row and copies the preloaded searches to their account. Optional `--transfer-from <email>` moves Ieuan's searches/settings to the new user. Document this in README under "Handing it over".

**Preload ~10 searches** for common resale brands (e.g. Ralph Lauren, Carhartt, Patagonia, Arc'teryx, Levi's vintage, Nike vintage, Stone Island, Stüssy, Barbour, Burberry) with sensible max prices, so the app is useful on first open.

## Repo layout
```
deal-finder/
  CLAUDE.md  PROGRESS.md  DECISIONS.md  HUMAN_TODO.md  README.md
  job/        # Python: fetchers/, scoring/, ai/, push/, run.py, config.py, tests/
  web/        # Vite React PWA
  supabase/   # migrations (SQL), seed.sql
  .github/workflows/hourly.yml
  launchd/    # fallback plist + install script
```

## Milestones (update PROGRESS.md as you go)
1. Repo scaffold, git init, install design skills (see Design quality), `.env.example`, `HUMAN_TODO.md` with all account/key steps (see below) — **write HUMAN_TODO.md first so Ieuan can do signups while you build.**
2. Supabase schema + migrations + seed (runnable locally against fixtures until keys exist).
3. eBay fetcher + comps (fixture tests; live once keys exist).
4. Poshmark + Depop fetchers (live tests from local machine AND a GitHub Actions run; decide on launchd fallback).
5. Scoring + signals + unit tests.
6. AI check with daily cap + graceful disable.
7. Push (VAPID keys generated by you, pywebpush).
8. PWA: all screens, auth, push subscription, deployed.
9. GitHub Actions hourly workflow green for 3 consecutive runs.
10. Polish: name, icon, colours, empty states, preloaded searches. Write `README.md` with a 5-step "install on iPhone" guide for the friend (Safari → Share → Add to Home Screen → open → enable notifications).

## Definition of done
- Hourly workflow runs green and writes real listings from all three sites (or eBay on Actions + Posh/Depop via launchd).
- At least one real push notification received on Ieuan's iPhone home-screen install (he confirms in HUMAN_TODO).
- `scripts/add_user.py` tested end to end with a second test email.
- Impeccable audit/critique run and important findings fixed; iPhone screenshots in `web/screenshots/`.
- Tests pass. `PROGRESS.md` shows all milestones checked. `README.md` explains operation, costs ($0), and how to fix a broken scraper.

## Human-only steps to put in HUMAN_TODO.md (refine with exact instructions)
- eBay Developers Program account → create a **Production** keyset → paste App ID (client id) and Cert ID (client secret). (Approval can take ~1 day — list this first.)
- GitHub: `gh auth login` in terminal (browser) so you can create the private repo and set secrets.
- Supabase: sign up, create a project (or `supabase login`), paste URL, anon key, service-role key.
- Vercel: `vercel login` (browser).
- Google AI Studio: create a free Gemini API key.
- Ieuan's own email for the magic-link login (the friend is added later via `scripts/add_user.py`; do NOT ask for the friend's email).
- At handover (not now): run `make add-user EMAIL=<friend>`, then the friend installs the PWA on their iPhone and taps "Enable notifications".
Use CLIs wherever possible so Ieuan only does logins, never configuration.
