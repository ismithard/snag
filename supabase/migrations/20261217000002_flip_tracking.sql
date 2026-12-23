-- Flip tracking + richer feed (2026-12-17). Additive only.

-- What was actually paid and what it sold for, so Bought becomes a real profit ledger.
alter table public.actions add column if not exists paid numeric(10,2);
alter table public.actions add column if not exists sold_price numeric(10,2);
alter table public.actions add column if not exists sold_at timestamptz;

-- New columns go at the end: create or replace view can only append.
create or replace view public.feed with (security_invoker = true) as
select
  l.id, l.site, l.site_listing_id, l.search_id, l.title, l.price, l.shipping_cost,
  l.url, l.image_urls, l.size, l.seller_rating, l.seller_sales_count,
  l.listed_at, l.first_seen_at,
  s.comp_price, s.est_profit, s.discount_pct, s.signal_score, s.signals,
  s.ai_score, s.ai_reason, s.deal_score,
  sr.label as search_label, sr.user_id,
  a.action, a.created_at as action_at,
  s.ai,
  cp.sample_size as comp_sample, cp.source as comp_source,
  a.paid, a.sold_price, a.sold_at,
  left(l.description, 600) as description,
  sr.category
from public.listings l
join public.scores s on s.listing_id = l.id
join public.searches sr on sr.id = l.search_id
left join public.comps cp on cp.search_id = l.search_id
left join public.actions a on a.listing_id = l.id and a.user_id = sr.user_id;

-- One line per search for the Searches screen: is it finding anything, and what does it resell for?
create or replace view public.search_stats with (security_invoker = true) as
select
  sr.id as search_id,
  count(l.id) filter (where l.first_seen_at > now() - interval '7 days') as deals_7d,
  max(l.first_seen_at) as last_found_at,
  max(sc.deal_score) filter (where l.first_seen_at > now() - interval '7 days') as best_7d,
  cp.median_active_price as comp_median, cp.sample_size as comp_sample, cp.source as comp_source
from public.searches sr
left join public.listings l on l.search_id = sr.id
left join public.scores sc on sc.listing_id = l.id
left join public.comps cp on cp.search_id = sr.id
group by sr.id, cp.median_active_price, cp.sample_size, cp.source;

grant select on public.feed, public.search_stats to authenticated;
