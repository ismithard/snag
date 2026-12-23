# Human to-do (Ieuan)

Only things that need you: logins, approvals, your phone. Claude does all configuration.
Keys go in **`~/Desktop/deal-finder/.env`** (open it with `open -e ~/Desktop/deal-finder/.env`; never commit it).

## Done
- [x] Supabase access token, Vercel token, Gemini key, login email, GitHub login (2026-12-17)
- [x] Vercel deploy block: repo now commits as Ieuan's Gmail (2026-12-17)

## Still open

### F. Let the hourly timer start scans in the new public repo (about 1 minute)
The code moved to the public repo **snag**. The timer's token can still only start the old one.
1. Open https://github.com/settings/personal-access-tokens (signed in as ismithard) and click **snag scheduler**.
2. Click **Edit**. Under **Repository access**, open **Select repositories** and add **snag**. Keep
   **snag-deal-finder** ticked for now.
3. Click **Update** at the bottom. Don't regenerate the token: the value in `.env` stays the same.
4. Tell Claude "token updated". Claude points the timer at the new repo and turns off scans in the old one.

Until then the old private repo keeps scanning every hour, so nothing stops.

### B. ~~eBay developer keys~~ DONE 2026-12-18 (exemption on, keys in .env and GitHub)
(The eBay developer account is under Ieuan's school address: sign in with that.) When eBay approves the Production keyset at https://developer.ebay.com/my/keys, copy **App ID (Client ID)** and
**Cert ID (Client Secret)** from the **Production** column into `.env`, then tell Claude "done"
(Claude pushes them to GitHub and runs the first eBay scan). Until then Snag scans Poshmark only and estimates
resale prices from Poshmark.

If eBay asks about **Marketplace Account Deletion**: choose the exemption ("I do not persist eBay data").
That's accurate: Snag never stores eBay usernames.

### A. ~~GitHub token for a backup scheduler~~ DONE 2026-12-18 (installed; pg_cron fires at :23 hourly)
GitHub's own hourly timer barely fires for this repo: on 2026-12-17 it ran once (13:32 UTC) in the first 12
hourly slots, so most hours nothing scans. Fix, at $0: the Supabase database (already running) asks GitHub
to start the scan at :23 past every hour. It needs a token that can **only** start Actions in this one repo.
1. Open https://github.com/settings/personal-access-tokens/new (signed in as ismithard).
2. **Token name**: `snag scheduler`. **Expiration**: the longest it offers (note the date; it stops working then).
3. **Repository access** → **Only select repositories** → pick **snag**.
4. **Permissions** → **Repository permissions** → **Actions** → **Read and write**. (Newer GitHub layout: click
   **Add permissions**, tick **Actions**, then set it to **Read and write**.) **Metadata: Read-only** gets added by
   itself; that's fine. Leave everything else alone.
5. **Generate token**, copy it (starts `github_pat_`), and add a line to `.env`: `GH_DISPATCH_TOKEN=github_pat_...`
6. Tell Claude "token added". Claude runs `.venv/bin/python scripts/dispatch_cron.py install`, which checks the
   token, stores it encrypted in Supabase Vault, and schedules the hourly trigger. If both GitHub's timer and
   this one fire in the same hour, the second one skips, so the marketplaces still see one scan an hour.

### C. ~~Install on your iPhone and confirm a notification arrives~~ DONE
1. On your iPhone, open **https://snag-tau.vercel.app** in **Safari**.
2. Tap **Share** → **Add to Home Screen** → **Add**.
3. Open **Snag** from the Home Screen. Sign in with your email and the password Claude gave you
   (also in `.env` as `OWNER_PASSWORD`). You can change it in Settings → Change password.
4. **Settings** → **Enable notifications** → **Allow**.
5. Tap **Send a test**. When the notification arrives, write `PUSH CONFIRMED` here:

   Push confirmation: PUSH CONFIRMED (Ieuan, 2026-12-17; also verified via the hourly job's pywebpush path → web.push.apple.com: ok)

### D. At handover (Christmas), not now
`make add-user EMAIL=<friend's email>` (add `TRANSFER_FROM=<your email>` to give them your searches).
It prints a password and a message to send them. They follow "Install on iPhone" in README.md.
Optional: print **`gift/snag-gift-card.pdf`** (5 × 7 in, any printer; "actual size") to tuck in a Christmas card.
It has a QR code to the app, the four install steps, and blank lines for their email, the password add-user
prints, and your name. Preview: `gift/snag-gift-card.png`.

### E. After handover: real sold prices to test the pricing against (optional, ~15 minutes, any time)
Ask your friend for their recent sales: on eBay, **Seller Hub → Orders → Download report** (a CSV); on Poshmark,
**Account → My Sales**. Copy 30-50 of them into `eval/golden.csv` (columns explained in `eval/README.md`), or just
drop the eBay CSV in the repo folder and ask Claude to convert it. Then `make eval-pricing LIVE=1` shows how close
Snag's estimates are on exactly the things they flip.
