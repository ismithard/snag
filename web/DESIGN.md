# Snag design system

## Direction: "swing tag on a ticker"
A reseller's tool that reads like a price board, with one object borrowed from the shop floor: the kraft
**swing tag**. Every deal wears a die-cut tag (punched hole, string) stamped with its deal score. That tag is the
single signature move; everything around it is quiet, dense and aligned like a quote list, so the
eye goes photo → tag → profit.

Why this and not a default: thrift vernacular (kraft tags, price-gun stickers, rack size rings) gives the brand;
the trading-board habits (tabular numerals, right-aligned money column, green/red deltas) give the speed.
It is not the cream-serif look, not black-with-acid-green, not a SaaS card kit.

## Palette
| Token | Light ("shop daylight") | Dark ("couch at night") | Job |
|---|---|---|---|
| `--ink` | `#1B2230` | `#E8E9E3` | text, primary buttons, selected tab |
| `--paper` | `#F1F2EE` | `#121621` | app ground |
| `--rack` | `#E2E5DE` | `#1B2131` | secondary surfaces: sheets, grouped lists, tab bar |
| `--line` | `#C9CDC4` | `#283042` | hairlines between rows |
| `--muted` | `#5A6170` | `#9AA1B0` | secondary text (≥4.5:1 on paper in both modes) |
| `--kraft` | `#CDA765` | `#B99555` | the swing tag |
| `--kraft-ink` | `#4A3517` | `#2E210D` | text stamped on the tag |
| `--sticker` | `#D9572E` | `#E8795C` | alert-level deals (tag turns into a price-gun sticker), destructive swipe |
| `--gain` | `#1D7347` | `#66BB8F` | estimated profit, positive deltas |
| `--loss` | `#B3261E` | `#FF8A80` | negatives, errors |

Navy ink instead of black; kraft and sticker are the only warm colours and only appear on tags, alerts and
the dismiss swipe. Primary action = ink fill with paper text. No gradients.

## Type
- **Schibsted Grotesk** (400/500/600/700, self-hosted via @fontsource): all UI text, including screen titles and the
  sign-in wordmark. Body 16px/1.45, labels 14px, captions 13px (floor 12px). Headings 600, not 700.
- **Anybody Variable** (self-hosted): numbers only (score on the tag, price, profit, totals), set slightly condensed
  (`font-stretch: 82%`, tag 78%) at weight 580 (tag 700). Always `font-variant-numeric: tabular-nums`.
- Scale (1.2): 12 · 13 · 14 · 16 · 19 · 21 · 24 · 28. Screen titles 28px Schibsted 600, tracking -0.025em.
  Sentence case everywhere; no all-caps labels, no eyebrow text.

**Quieter pass (2026-12-18, Ieuan asked for "more mature and sleek"):** titles moved off the heavy condensed poster
face, numerals lightened, the sticker orange desaturated, the tag lost its drop shadow and most of its tilt (-5°), the
tab bar sits on paper with a hairline, notes are full tinted panels instead of a coloured bar down one side, and the
last uppercase labels went to sentence case. The swing tag stays the one signature object.

## Spacing, radius, elevation
- 4-pt scale: 4, 8, 12, 16, 20, 24, 32, 48. Screen side padding 16. Rows 12 vertical.
- Radius is per job, not uniform: rows 0 (full-bleed, hairline separated), thumbnails 6, inputs/buttons 10,
  sheets 20 (top corners), tag = die-cut (clipped corners + hole), switches/pills full.
- Elevation only on things that float: bottom sheet `0 -8px 32px rgb(15 20 30 / .18)`, tab bar uses a
  hairline top border on paper (not a rack-filled slab) instead of a shadow. Rows never have shadows.

## Layout
- Feed is a dense quote list, not cards: 88px thumbnail left, title + search label + signals middle,
  right column of money (price over profit), the swing tag hanging off the thumbnail's top-left corner.
- Four-tab bar (Deals, Searches, Saved, Settings), Phosphor icons, regular → fill when active. No FAB.
- Details open as a bottom sheet (photos carousel, profit breakdown, reasons, actions in thumb reach).
- Safe areas respected (`env(safe-area-inset-*)`); every tap target ≥44px.

## Motion
- 180–240ms, ease-out `cubic-bezier(.2,.8,.2,1)`.
- One authored moment: when you save or buy a deal, its tag swings on its string (damped rotate) before the row
  leaves. Swipe right = save (ink), swipe left = dismiss (sticker), with the action word revealed under the row.
- `prefers-reduced-motion`: no swing, rows fade.

## Iconography
Phosphor Icons only (`@phosphor-icons/react`), regular weight 24px in tabs, 20px inline; fill weight for the
active tab. No emoji, no unicode glyph icons.

## App icon
Navy ground, a kraft swing tag tilted 12°, white string through the hole, nothing else.

## Components added 2026-12-17
- **Kraft note** (offer suggestion, market note in the search editor, swipe hint): kraft tinted ground
  (`color-mix(kraft 10–12%, paper)`), radius 10, a kraft hairline (40%) on the offer and market note. No side rule.
  Used for advice, never for errors.
- **Callout** (AI warnings): bordered box. `callout-bad` (may be fake) uses the loss colour at 9% fill / 45%
  border; `callout-warn` (flaws) uses kraft. Filled WarningOctagon icon. Always says what Snag did about it
  ("Kept out of your alerts").
- **Scoreboard** (Bought): a till-receipt total on rack: dashed top edge, square top corners, sentence-case muted
  labels, Anybody numerals, the profit cell larger and right-aligned. Zero is ink, not green.
- **Chips** (feed filter, quick-start templates): pill, hairline border, selected = ink fill. Counts in Anybody.
  The sort control is a rack-filled pill with a caret at the start of the chip row, split by a hairline rule.
- **New mark**: small sticker-orange pill "New" in the row meta. The header adds "· N new" in sticker orange.
- **Flip panel** (bought deal sheet): rack panel, status pill (outline "To sell", gain-filled "Sold …"),
  editable paid value shown with a dotted underline.
- **Pull to refresh**: muted label + arrow above the header; arrow flips and label inks at the trigger point.
- **Deal sheet head**: title, then price in Anybody 26px with the profit beside it in gain green, so the two numbers
  that decide a buy sit above the fold; the ledger below is the working.
- **Sold-price links**: under the ledger, muted lead-in, ink links underlined in the hairline colour (inks on press).
- **Photo viewer**: tap a photo for full screen on pure black in both themes (photos read truest on black), count in
  Anybody at top left, double-tap zooms 2.5x at the tap point and pans; Escape/X closes back to the sheet.
- **Size in rows**: shortened (Medium → M) and in ink semibold, so it reads before the search label.
- **Site tabs** (Deals, UK buyers only): the same segmented control as Saved/Bought, above the chip row, counts in Anybody.
  UK prices lead with pounds at full size, with "≈ $" in muted numerals under (row) or beside (sheet) them.
