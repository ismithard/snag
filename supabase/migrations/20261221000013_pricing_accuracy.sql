-- Pricing accuracy (2026-12-21). Additive only.

-- A search's comps: their spread, the eBay categories they're in, this brand's eBay Brand values, and the
-- active->sold factor (0.85 until the sold watch has enough data for this search).
alter table public.comps add column if not exists p25 numeric(10,2);
alter table public.comps add column if not exists p75 numeric(10,2);
alter table public.comps add column if not exists categories jsonb;
alter table public.comps add column if not exists brands jsonb;
alter table public.comps add column if not exists sold_factor numeric(4,3);

-- Each deal's resale range (low/high end of its comps, in sold terms) and the factor used.
alter table public.scores add column if not exists comp_low numeric(10,2);
alter table public.scores add column if not exists comp_high numeric(10,2);
alter table public.scores add column if not exists comp_factor numeric(4,3);

-- Listings seen once (comps, and the deals Snag showed) and looked at again days later: did they sell?
-- Service role only (RLS on, no policies).
create table if not exists public.price_watch (
  site text not null,
  item_id text not null,
  query text not null,                 -- the search's brand + keywords, lower case: shared by identical searches
  kind text not null check (kind in ('comp', 'deal')),
  title text,
  ask numeric(10,2) not null,          -- asking price when first seen
  leaf_id text,
  first_seen_at timestamptz not null default now(),
  next_check_at timestamptz not null,
  last_checked_at timestamptz,
  checks integer not null default 0,
  status text not null default 'watching' check (status in ('watching', 'sold', 'ended', 'unsold', 'gone')),
  ended_at timestamptz,
  sold_price numeric(10,2),
  primary key (site, item_id, query)
);
alter table public.price_watch enable row level security;
create index if not exists price_watch_due on public.price_watch (status, site, next_check_at);
create index if not exists price_watch_query on public.price_watch (query, kind, status);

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
  case when s.comp_basis in ('listing', 'similar') then s.comp_n else cp.sample_size end as comp_sample,
  case when s.comp_basis = 'listing' then 'ebay' when s.comp_basis = 'similar' then 'poshmark' else cp.source end as comp_source,
  a.paid, a.sold_price, a.sold_at,
  left(l.description, 600) as description,
  sr.category,
  s.alerted_at,
  s.comp_basis,
  l.prev_price, l.price_dropped_at,
  sr.brand as search_brand,
  s.comp_word,
  s.comp_low, s.comp_high, s.comp_factor
from public.listings l
join public.scores s on s.listing_id = l.id
join public.searches sr on sr.id = l.search_id
left join public.comps cp on cp.search_id = l.search_id
left join public.actions a on a.listing_id = l.id and a.user_id = sr.user_id;

create or replace view public.search_stats with (security_invoker = true) as
select
  sr.id as search_id,
  count(l.id) filter (where l.first_seen_at > now() - interval '7 days') as deals_7d,
  max(l.first_seen_at) as last_found_at,
  max(sc.deal_score) filter (where l.first_seen_at > now() - interval '7 days') as best_7d,
  cp.median_active_price as comp_median, cp.sample_size as comp_sample, cp.source as comp_source,
  cp.sold_factor as comp_factor
from public.searches sr
left join public.listings l on l.search_id = sr.id
left join public.scores sc on sc.listing_id = l.id
left join public.comps cp on cp.search_id = sr.id
group by sr.id, cp.median_active_price, cp.sample_size, cp.source, cp.sold_factor;

grant select on public.feed, public.search_stats to authenticated;
