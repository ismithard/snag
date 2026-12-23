# Snag: product truth

(Written from the build brief in CLAUDE.md; the owner is hands-off, so these are labelled brief assumptions.)

**Who:** one clothing reseller (a gift from Ieuan), flipping branded secondhand clothes: Ralph Lauren, Carhartt,
Patagonia, Arc'teryx, vintage Levi's/Nike, Stone Island, Stüssy, Barbour, Burberry.

**Job:** every hour the app scans eBay and Poshmark (Depop blocks automated access) for their saved searches, works
out what each listing would resell for, and pings their iPhone when one is a clear flip. They decide in seconds:
open it and buy, save it, or dismiss it.

**Where they use it:** iPhone, home-screen app. Glanced at between thrift runs (bright shops, one hand, standing),
and scrolled in the evening on the couch (dark). Push notification → open → decide is the core loop.

**What matters most:** trust in the numbers (price, estimated profit, why it's flagged), speed of triage, and that
alerts are rare enough to act on.

**Constraints:** $0/month. Web app (PWA), iOS 16.4+ for push. No fake data anywhere: every number on screen comes
from a real listing or real settings.

**Tone:** plain, direct, a bit of shop-floor warmth. No hype words.
