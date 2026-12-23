-- Listing-level comps: when a deal was priced from eBay matches for its own title rather than the search median.
alter table public.scores add column if not exists comp_basis text not null default 'search';
alter table public.scores add column if not exists comp_n integer;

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
  case when s.comp_basis = 'listing' then s.comp_n else cp.sample_size end as comp_sample,
  case when s.comp_basis = 'listing' then 'ebay' else cp.source end as comp_source,
  a.paid, a.sold_price, a.sold_at,
  left(l.description, 600) as description,
  sr.category,
  s.alerted_at,
  s.comp_basis
from public.listings l
join public.scores s on s.listing_id = l.id
join public.searches sr on sr.id = l.search_id
left join public.comps cp on cp.search_id = l.search_id
left join public.actions a on a.listing_id = l.id and a.user_id = sr.user_id;
