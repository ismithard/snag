-- Searches for things that aren't clothing (phone cases, homeware...): category 'other'. The scanner looks across
-- all of eBay for them and skips the clothing-only filters. Shipping estimate defaults to $6.
alter table public.searches drop constraint if exists searches_category_check;
alter table public.searches add constraint searches_category_check
  check (category in ('accessories','tops','bottoms','outerwear','shoes','other'));

alter table public.settings alter column shipping_estimates set default
  '{"accessories":5,"tops":8,"bottoms":9,"outerwear":12,"shoes":15,"other":6}'::jsonb;
update public.settings set shipping_estimates = shipping_estimates || '{"other":6}'::jsonb
  where not shipping_estimates ? 'other';
