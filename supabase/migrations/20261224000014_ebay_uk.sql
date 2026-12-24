-- eBay UK as its own source, for users who buy there. Additive only.
alter table public.settings add column if not exists uk_buying boolean not null default false;

-- price and shipping_cost stay in USD everywhere; these keep what the seller asks in their own currency.
alter table public.listings add column if not exists orig_price numeric(10,2);
alter table public.listings add column if not exists orig_currency text;
alter table public.listings drop constraint if exists listings_site_check;
alter table public.listings add constraint listings_site_check check (site in ('ebay','ebay_uk','poshmark','depop'));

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
  s.comp_low, s.comp_high, s.comp_factor,
  l.orig_price, l.orig_currency
from public.listings l
join public.scores s on s.listing_id = l.id
join public.searches sr on sr.id = l.search_id
left join public.comps cp on cp.search_id = l.search_id
left join public.actions a on a.listing_id = l.id and a.user_id = sr.user_id;

grant select on public.feed to authenticated;
