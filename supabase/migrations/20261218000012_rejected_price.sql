-- Item comps that price a listing below the search's minimum profit are remembered here too (reason
-- 'below min profit'), with the price it was judged at, so the same listing isn't re-priced against eBay every
-- hour. A real price cut below that price brings it back for another look. Photo-check rejects leave price null.
alter table public.rejected_listings add column if not exists price numeric;
