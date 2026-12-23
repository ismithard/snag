# Design audit and critique (2026-12-17)

Run against Impeccable's `audit` and `critique` playbooks, on the built app at iPhone 15 Pro size (Playwright,
Chrome engine, light and dark), plus `impeccable detect` on `web/src`, `index.html` and the live sign-in page
(0 findings). Swipe was exercised with synthesized pointer drags; real touch on a phone is still untested.

## Audit health

| # | Dimension | Before | After | Key finding |
|---|---|---|---|---|
| 1 | Accessibility | 2 | 3 | switches had no accessible name; white on orange 3.4:1; toast Undo 2.3:1 in dark |
| 2 | Performance | 2 | 3 | 88px rows were loading 1600px photos; fonts precached in 5 scripts |
| 3 | Theming | 3 | 4 | full token set, designed dark palette; only brand dots (eBay/Poshmark) are literal colours |
| 4 | Responsive | 3 | 3 | segmented control 38px, switch hit area 31px; swipe lost to native image drag |
| 5 | Implementation integrity | 3 | 4 | block elements inside the row `<button>`; detector clean |

## Findings and what happened

| Pri | Finding | Fix |
|---|---|---|
| P1 | Search/quiet-hours switches unnamed for VoiceOver (aria-label sat on the `<label>`, input had no name) | label moved onto each input |
| P1 | Sticker tag + Dismiss swipe text: white on `#F0592B` = 3.4:1 (fails 4.5 for 15px text) | sticker ink is now near-black brown, 5.5:1 |
| P1 | Toast "Undo" in dark mode: kraft on light toast = 2.3:1 | own `--toast-action` token, 6.4:1 |
| P1 | Row thumbnails downloaded full-size photos (s-l1600 / l_) | `thumb()` rewrites to eBay s-l300 / Poshmark s_ |
| P1 | Swipe-to-save didn't start when the drag began on the photo (native image drag cancelled the pointer) | `draggable=false` + `-webkit-user-drag: none` |
| P2 | Segmented sort control 38px tall | 42px buttons in a 48px track |
| P2 | Switch hit area 51×31 | invisible input extended to 59×45 |
| P2 | `<div>`/`<p>` inside the row `<button>` (invalid content model) | converted to spans |
| P2 | Reduced motion killed every animation to 1ms, including the feedback of a sheet opening | sheets/toasts crossfade instead of slide; tag swing removed |
| P2 | Detail sheet: photos took 60% of the screen so the profit breakdown sat under the sticky actions; close button floated left | photos capped at 40vh; close pinned right |
| P2 | "I bought it" wrapped to three lines | "Bought" |
| P2 | Row meta (site, search, time) wrapped to three lines | one line: site, age ("12m"), search name ellipsized |
| P2 | Notification nudge couldn't be dismissed | X hides it (remembered on the device) |
| P3 | Fonts: every unicode subset precached | Latin only |
| P3 | Sheet doesn't trap focus for keyboard users | left: Escape and the close button work; iPhone-first app |
| P3 | Bundle 521 KB (149 KB gzip), mostly supabase-js + React | left: loads once, then served from the service worker |

## Critique (Nielsen heuristics, 0–4)

| Heuristic | Score | Note |
|---|---|---|
| Visibility of system status | 4 | "Last scan 12 min ago", per-site scan status in Settings, banner when a site fails |
| Match with the real world | 4 | reseller vocabulary: comps, flip, "sells ~$74", the swing tag itself |
| User control and freedom | 3 | every save/dismiss has Undo; no bulk clear |
| Consistency | 4 | one row component across Deals/Saved/Bought, one sheet, one button vocabulary |
| Error prevention | 3 | form validation on searches; deleting a search has no confirm (low cost, re-creatable) |
| Recognition over recall | 4 | reasons spelled out on every deal, profit maths itemised |
| Flexibility | 3 | swipe for speed, tap for detail; sort by best/profit/newest |
| Aesthetic and minimalist | 4 | one loud element (the tag), everything else quiet; no cards, no gradients |
| Error recovery | 3 | errors say what to do ("Check your connection and try again") |
| Help | 3 | empty states explain the hourly cycle; README has the iPhone guide |

Most important open risk: every Poshmark-comp deal that's ≥50% under comps scores 71 and so is "hot".
With eBay comps (sold-price proxy) the spread will widen; revisit the 70 default after a few days of real data.
