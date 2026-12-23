-- Listings the photo check threw out (not the searched item, or children's). They aren't stored as deals, so
-- without this they came back as new every hour and cost another AI call. Only the scanner (service role) uses it:
-- RLS on with no policies keeps it out of the app's reach.
create table if not exists public.rejected_listings (
  user_id uuid not null references auth.users(id) on delete cascade,
  site text not null,
  site_listing_id text not null,
  reason text,
  created_at timestamptz not null default now(),
  primary key (user_id, site, site_listing_id)
);
alter table public.rejected_listings enable row level security;
