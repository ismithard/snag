# Progress

Deadline: on the friend's iPhone by 2026-12-24. Last updated 2026-12-19 ~01:40 UTC.

## Milestones
- [x] 1. Scaffold, git, design skills (frontend-design + Impeccable), .env.example, HUMAN_TODO.md
- [x] 2. Supabase schema + RLS + trigger + seed, applied to hosted project `snag` (us-east-1)
- [x] 3. eBay fetcher + comps: live since 2026-12-18 (keys in .env + GitHub secrets; first Actions run 50271639355 green, 13/13 searches, 7 listings saved)
- [x] 4. Poshmark live (Mac and GitHub Actions). Depop blocked everywhere (403), documented; launchd fallback written, not needed
- [x] 5. Scoring + signals + unit tests (119 passing + 20 web)
- [x] 6. AI check (Gemini free, 2/run, 50/day cap, graceful disable) verified live
- [x] 7. Push verified on Ieuan's iPhone (Vercel test function + hourly job's pywebpush path, both delivered via Apple)
- [~] 8. PWA built, all screens, sign-in, deployed at https://snag-tau.vercel.app (latest build live)
- [x] 9. Hourly workflow green 3 in a row (11:23, 12:23, 13:23 UTC 2026-12-18) via the pg_cron backup trigger
- [~] 10. Polish: name/icon/colours/empty states/preloaded searches/README done; iPhone screenshots in web/screenshots; audit in web/AUDIT.md

## Verified
- `make test`: 200 + 21 passed
- Real Poshmark scan wrote 7 scored listings; AI reasons stored
- GitHub Actions dry run: Poshmark 10/10 searches OK from Actions IPs
- add_user.py end to end with two test accounts (create, sign in, transfer, reset password, delete)
- RLS: owner sees own rows; anon sees nothing; public sign-up refused
- /api/test-push: 401 without session, 200 with session

## Overnight improvements (2026-12-17, while Ieuan slept)
- Bought → flip ledger (paid / sold for / real profit), paid prompt on Bought, Mark sold
- AI veto: likely fakes hidden + never alert; damaged items warned + never alert; condition and red flags shown
- Suggested opening offer, seller's description, comp sample size, listed-ago on the deal sheet
- Feed: sort pill + per-search filter chips, New marks, one-time swipe hint, pull to refresh, scan stats in the empty state
- Searches: resale estimate + deals this week per search, buy-ceiling explanation, quick-start templates, safer delete
- Settings: threshold shows how many alerts it would have sent last week; saves merge + flush
- Job: kids' sizes and multi-item listings filtered (also from comps), same listing across searches kept once,
  AI budget banks quiet hours (up to 6/run), digest push for deals held during quiet hours,
  listing-level eBay comps ready for when keys arrive
- Price drops: listings already in the feed are re-scored when cut 10%+ and can alert again (always for Saved
  deals); old price shown struck through
- Non-clothing filter (books about the brand, dust bags/boxes sold alone, paper bags, stickers)
- Searches explain why a search is quiet (nothing under max / nothing in size / resale too low for min profit)
- Tap the tag for a score breakdown; share button on deals; instant feed paint from a local cache
- Sunday-evening recap push; new accounts default to quiet hours 11pm-8am
- Web unit tests (vitest) alongside pytest: `make test` runs both (80 + 11)
- Cron moved to :23 (no :00 schedules had fired); workflow disabled/re-enabled at 05:41 UTC to re-register it

## Daytime improvements (2026-12-17)
- Deal sheet: price and profit under the title; eBay/Poshmark **sold** search links for the item; full-screen
  photos with double-tap zoom
- Feed rows show the size; feed warns when scans stall 3+ hours
- Bought: days held on unsold flips; copyable relisting title
- Searches take several sizes ("M, L, XL"); 32x30 searches match size fields; editor offers a workable minimum
- Job: children's clothes caught by size field / Poshmark Kids department / photo check; parts sold alone (hood,
  liner) dropped; photo check says whether it's the searched item; AI reasons name the item and the catch;
  each listing priced against same-model siblings in its own search results (no extra requests)
- Printable gift card with QR code (gift/snag-gift-card.pdf)
- Reselling on Poshmark/Depop drops the shipping-out cost (buyer pays); every profit in the app follows the
  current settings, so the deal sheet's ledger always adds up; bought deals show what they made up top
- First live run of similar-listing pricing (19:09 UTC) over-priced RL belts off "leather" and sent bad alerts:
  fixed (materials/eras/garment words ignored, raises capped at 1.5x), stem matches like "belted" dropped,
  bad listings deleted; validated by a 22:04 run (green, 2 pushes, sensible prices)
- Pet/doll clothes filtered; photo viewer keeps keyboard focus; libraries split out so app updates are ~22 KB

## Next
1. Watch eBay results for fake deals (`item comp`, `similar comp`, `dropping` lines in the run logs). The item-comp
   backlog drained after the 2026-12-18 fix (held 50 → 33 → 16 → 0 by 17:23 UTC).
2. Handover at Christmas: `make add-user EMAIL=<friend>`, gift card, re-take screenshots if the UI changes again.

## eBay go-live (2026-12-18)
- Keys from Ieuan's eBay developer account (on his TAMU address); keyset needed the Marketplace Account Deletion exemption
  before eBay accepted it (401 invalid_client until then).
- First dry run's fake deals fixed: brand look-alikes ("Carhartt Style"), Stone Island Junior, coat liners sold alone.
- Item comps 20/run; new listings past that are held for the next run instead of stored at the search-wide median.

## Scoring round (2026-12-18)
- Score = 40% discount (full at 70% off) + 20% dollar profit (full at $75) + 25% signals + 15% photo check.
- eBay Best Offer switch no longer scores (`best_offer`, 0 pts); comps matched on gender and condition; search-wide
  eBay comps used-only; Paolo Gucci filtered. Photo-check rejects remembered (`rejected_listings`, kept 21 days) so they don't
  cost an AI call every hour. Stored deals re-scored (`scripts/rescore.py`). Web breakdown updated, deployed.

## Non-clothing searches (2026-12-18)
- Search Type "Other (not clothing)": eBay scoped to the query's own category + Brand aspect; clothing-only rules skipped.

## Pricing accuracy (2026-12-21)
- Comps keep to the brand's eBay Brand values; item comps look in the listing's own eBay category
- A different kind of item from the search (tie in a belt search) is priced against its own kind or dropped
- Each deal stores a resale range; losing money at the low end means feed only, no alert
- Sold watch (daily): comps and deals looked at again on day 10 and 30; per-search sold factor learned from it
- `make eval-pricing` reports estimate accuracy against the ledger, the sold watch and eval/golden.csv
- Groq fallback restored (new key, Qwen 3.8; Llama 4 Scout retired)

## Public repo, more brands, eBay UK (2026-12-24)
- Public repo `ismithard/snag` created with a clean history. Scans still run from the private archive until the
  scheduler token can start it (HANDOFF.md B). Push keys are in place.
- Eloise: 28 brand searches added (46 in all); eBay UK scanned for her, with UK eBay / US eBay / Poshmark tabs.

## Known issues
- Heather's Wildflower case search now scans eBay (Type: Other) but can't clear its $10 minimum profit: genuine cases
  resell for ~$19 after the 0.85 cut, so a $15 buy loses money after fees and shipping. Her settings, not a bug.
- Depop can't be scanned automatically (site blocks bots). "Check Depop by hand" link per search.
- With Poshmark-only comps, most qualifying deals score ~71 (just over the alert line).
- GitHub's scheduled runs are rare for this repo (see milestone 9); until the backup trigger is installed, scans
  happen only when GitHub's timer fires or a run is started by hand. The feed now says when scans have stalled.
- With Poshmark-only comps, about half the preloaded searches (cheap lines like Polo knits, vintage Nike, Levi's)
  can't clear their minimum profit at any buy price; eBay comps should lift them.
