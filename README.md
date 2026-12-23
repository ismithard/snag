# Snag

An iPhone app that checks eBay and Poshmark every hour for underpriced branded clothes, works out what each
listing would resell for, and sends a notification when one is worth flipping. Everything else lands in the
Deals feed.

Live app: **https://snag-tau.vercel.app**

## Install on iPhone (for the person using it)

1. Open **https://snag-tau.vercel.app** in **Safari** (it has to be Safari).
2. Tap the **Share** button, then **Add to Home Screen**, then **Add**.
3. Open **Snag** from your Home Screen (not from Safari) and sign in with the email and password you were given.
4. Go to **Settings** and tap **Enable notifications**, then **Allow**.
5. Tap **Send a test**. A notification should arrive in a few seconds. That's it: Snag checks every hour.

Using it:
- Swipe a deal **right to save** it, **left to dismiss** it, or tap it for photos, the profit breakdown, a
  suggested opening offer and the seller's description.
- Tap **Bought** when you buy one and enter what you paid. When it sells, open it under **Saved → Bought** and
  enter the sale price: Snag keeps a running total of spent, sold and real profit.
- If the photo check thinks a listing is fake or damaged, the deal says so in a box at the top and never sends an
  alert. Likely fakes are hidden from Deals altogether.
- **Searches** shows what each search resells for and how many deals it found this week. A quiet search says
  why (nothing listed under your max price, nothing in your size, or nothing cheap enough to flip), and opening
  one tells you the highest buy price that still makes your minimum profit.
- When a seller **cuts the price** on a deal you've already seen, it comes back marked New with the old price
  crossed out. A cut on something you **saved** always sends an alert.
- Sunday evening you get one recap: how many deals the week turned up, the best one, and what your sold flips
  made.
- Tap the orange **tag** on a deal to see what its score is made of. Pull down on Deals to refresh, and use the
  share button on a deal to send it to someone.
- On a deal, **eBay sold / Poshmark sold** open those sites' sold listings for the same item, to check the
  resale estimate against real sales. Tap a photo for full screen; double-tap to zoom in on a tag or a flaw.
- When you're ready to list a flip, open it under Bought: **Title for your listing** has a clean title (brand
  first, the model the photo check spotted, size) to copy into eBay or Poshmark.
- Sell on Poshmark or Depop rather than eBay? Pick it under **Settings → Where you resell**: fees change and the
  shipping-out cost drops (the buyer pays it there), and every deal's profit updates straight away.
- A search can take several sizes: type `M, L, XL` in Size. Unsold flips under Bought show how long you've held
  them ("held 12d").
- Not just clothes: set a search's **Type** to **Other (not clothing)** for phone cases, homeware and the like. Put
  the exact model in Keywords (`case iPhone 15 Pro Max`). Snag then searches the eBay category that fits and keeps to
  listings eBay files under that brand, and skips the clothing-only rules (sizes, kids' clothes, garment parts).

## Handing it over

Done from this Mac, in Terminal, in the project folder (`cd ~/Desktop/deal-finder`):

```
make add-user EMAIL=friend@example.com
```

That creates their account with default settings and the ten preloaded searches, starts a scan so their Deals
screen isn't empty when they first open it, and prints a sign-in password plus a message to send them. To give them *your* tuned searches and settings instead:

```
make add-user EMAIL=friend@example.com TRANSFER_FROM=you@example.com
```

Your searches, the deals found for them, and your saves/buys move to them; your own account gets fresh copies
of the preloaded searches. Forgotten password: `make reset-password EMAIL=friend@example.com`.

**Gift card.** `gift/snag-gift-card.pdf` is a 5 × 7 in printable card: QR code to the app, the install steps, and
blank lines to hand-write their email and password. Rebuild it after changing the wording in
`gift/card.template.html` with `.venv/bin/pip install segno && .venv/bin/python gift/build.py`.

Why passwords and not email links: on iPhone, a link in an email opens in Safari, which doesn't share its
sign-in with the Home Screen app, and Supabase's free email sender only delivers to the project owner anyway.

## How it works

```
GitHub Actions (every hour at :23, free)  ──►  job/run.py
   fetch eBay (official Browse API) + Poshmark (its public search JSON)
   → drop listings already seen (unless the price was cut 10%+) → filter (size, max price, excluded words,
     children's clothes, multi-item lots, parts sold alone, things that aren't clothing)
   → comp price: median of similar active eBay Buy It Now listings (outliers removed, this brand's eBay Brand
     values only, so no "Paolo Gucci" in Gucci's comps) × the search's sold factor (0.85 until the sold watch
     below has data for it), refreshed daily; the low and high end of the comps (25th/75th percentile) give a
     range, and a deal that would lose money at the low end stays in the feed but never alerts.
     The best 20 candidates per run are re-priced against eBay listings for their own title (same gender,
     condition and eBay category); the rest wait for a later run. A listing that's a different kind of item
     from the search's comps (a tie in a belt search) must be priced against its own kind there, or it's dropped.
     Until eBay is connected: Poshmark asking prices, and each listing is priced against the results of its
     own search that share its model word ("synchilla", "kyanite") when 5+ do
   → est. profit = comp − price − shipping in − shipping out (none if you resell on Poshmark/Depop) − fees
   → seller signals (misspelled brand, few photos, new seller, OBO, stale, brand only in description)
   → Gemini checks the best few per run (max 50/day, unused quiet-hour budget carries over): authenticity,
     condition, red flags, one-line reason, and whether it's really the kind of item searched for. A likely
     fake or damaged item is capped and never alerts; a children's piece or the wrong item is dropped.
   → deal score 0–100 → save to Supabase → push alert if score ≥ your threshold (and not quiet hours)

GitHub Actions (daily, 09:41 UTC)  ──►  job/watch.py, the sold watch
   looks again at comps and deals 10 and 30 days after they were seen: sold, ended, or still for sale.
   That's the only free source of sold prices; each search's sold factor is learned from it.
   `make eval-pricing` reports it, with the Bought ledger and eval/golden.csv (hand-checked sold prices).

Supabase (free): Postgres + sign-in + row-level security; optionally pg_cron as a backup hourly trigger
  (scripts/dispatch_cron.py), because GitHub's own timer often skips hours. A scan that finds another
  finished under 40 minutes ago skips, so the marketplaces still see one scan an hour.
Vercel (free): the PWA (React) + one function that sends test notifications
```

Scoring numbers all live in `job/config.py`. Deal score = 40% discount (70% under comps scores full marks) +
20% dollar profit ($75 scores full marks) + 25% seller signals + 15% AI (without the AI, the rest are rescaled).

**Depop is not scanned.** Depop answers "403 not authorized" to every automated request (from GitHub's servers
and from a home connection alike), and getting around that would mean defeating their bot protection. The
fetcher exists but is off; each search has a "Check Depop by hand" button instead.

## Costs: $0/month

| Service | Free tier used | Our usage |
|---|---|---|
| GitHub Actions (private repo) | 2,000 min/month | ~1 min per hourly run ≈ 750–1,500 min |
| Supabase | 500 MB database, 50k users | a few MB; listings older than 21 days are pruned unless saved/bought |
| Vercel Hobby | static hosting + functions | one tiny function |
| Google Gemini | AI Studio free tier | capped at 50 calls/day in code |
| eBay Browse API | 5,000 calls/day | ~250/day |

No card is on file anywhere. If a free tier disappears, the app degrades instead of billing: no Gemini key → no
AI line, everything else works.

## Operating it

```
make test            # unit tests
make dry-run         # full scan against the real sites, writes nothing, prints the deals it would save
make run             # one real scan from this Mac
make deploy          # rebuild + deploy the app to Vercel
make secrets         # copy .env values into GitHub Actions secrets
make migrate         # apply database changes in supabase/migrations
```

`python -m job.run --site poshmark --search patagonia --dry-run` narrows a run to one site and one search.

Watch the hourly runs at GitHub → the repo → **Actions** → *Hourly scan*. Settings → Scanning in the app also
shows what each site returned on the last run.

### If a scraper breaks

Symptoms: the app shows "Poshmark didn't answer on the last scan", or the Actions log has `poshmark failed`.
A run where every site fails exits with an error, so GitHub emails the repo owner about it (Settings →
Notifications on github.com controls that email).

1. Run `make dry-run` locally. If it works from the Mac but not from GitHub, GitHub's servers are being
   blocked: install the Mac fallback (`make launchd-install` scans every hour at :30 while the Mac is on), then
   set the repo variable `SCAN_SITES` to `ebay` so GitHub stops trying (GitHub → Settings → Secrets and
   variables → Actions → Variables).
2. If it fails everywhere, the site changed its response. Open the site's search page in Chrome, DevTools →
   Network → filter "Fetch/XHR", search for something, and find the request that returns listings JSON.
   Update the URL/params in `job/fetchers/<site>.py` and the field names in its `parse_item`. Save a fresh
   response as a fixture in `job/tests/fixtures/` and run `make test`.
3. A 403/429 automatically pauses that site for 6 hours (`job/.state/backoff.json`), so a block never turns
   into hammering.

eBay uses the official API, so it only breaks if the keys are revoked: check developer.ebay.com/my/keys (signed in with Ieuan's school address, which the eBay developer account is under).

## Project layout

```
job/        hourly pipeline: fetchers/, scoring/, ai/, push/, run.py, config.py, tests/
web/        the PWA (Vite + React + TypeScript), web/DESIGN.md, web/screenshots/
supabase/   migrations + seed (preloaded searches)
scripts/    bootstrap_supabase, migrate, configure_auth, deploy_web, add_user, set_gh_secrets
launchd/    Mac fallback runner
.github/workflows/hourly.yml
```

Decisions and their reasons: `DECISIONS.md`. Build status: `PROGRESS.md`.
