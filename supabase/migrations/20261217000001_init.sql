-- Snag schema. Applied by scripts/migrate.py (Management API) or `supabase db push`.

create extension if not exists pgcrypto;

-- ---------- saved searches ----------
create table if not exists public.searches (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  label text not null,
  brand text not null,
  keywords text not null default '',
  exclude_keywords text not null default '',
  size text not null default '',
  category text not null default 'tops'
    check (category in ('accessories','tops','bottoms','outerwear','shoes')),
  max_price numeric(10,2) not null,
  min_profit numeric(10,2) not null default 10,
  active boolean not null default true,
  created_at timestamptz not null default now()
);
create index if not exists searches_user_idx on public.searches(user_id);

-- template searches copied to every new account (no user_id)
create table if not exists public.search_templates (
  id serial primary key,
  label text not null,
  brand text not null,
  keywords text not null default '',
  exclude_keywords text not null default '',
  size text not null default '',
  category text not null,
  max_price numeric(10,2) not null,
  min_profit numeric(10,2) not null default 10,
  unique (label)
);

-- ---------- listings ----------
create table if not exists public.listings (
  id uuid primary key default gen_random_uuid(),
  site text not null check (site in ('ebay','poshmark','depop')),
  site_listing_id text not null,
  search_id uuid not null references public.searches(id) on delete cascade,
  title text not null,
  description text,
  price numeric(10,2) not null,
  shipping_cost numeric(10,2),           -- null = unknown
  url text not null,
  image_urls text[] not null default '{}',
  size text,
  seller_name text,                      -- never stored for eBay (see DECISIONS.md)
  seller_rating numeric(5,2),
  seller_sales_count integer,
  listed_at timestamptz,
  first_seen_at timestamptz not null default now(),
  raw jsonb,
  -- unique per site, per search: the same listing may match two people's searches
  unique (site, site_listing_id, search_id)
);
create index if not exists listings_search_idx on public.listings(search_id, first_seen_at desc);

-- ---------- comps ----------
create table if not exists public.comps (
  search_id uuid primary key references public.searches(id) on delete cascade,
  median_active_price numeric(10,2),
  sample_size integer not null default 0,
  source text not null default 'ebay',
  computed_at timestamptz not null default now()
);

-- ---------- scores ----------
create table if not exists public.scores (
  listing_id uuid primary key references public.listings(id) on delete cascade,
  comp_price numeric(10,2),
  est_resale numeric(10,2),
  est_profit numeric(10,2),
  discount_pct numeric(6,2),
  signal_score integer not null default 0,
  signals text[] not null default '{}',
  ai_score integer,
  ai_reason text,
  ai jsonb,
  deal_score integer not null default 0,
  alerted_at timestamptz,
  scored_at timestamptz not null default now()
);
create index if not exists scores_deal_idx on public.scores(deal_score desc);

-- ---------- user actions ----------
create table if not exists public.actions (
  id uuid primary key default gen_random_uuid(),
  listing_id uuid not null references public.listings(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  action text not null check (action in ('saved','dismissed','bought')),
  created_at timestamptz not null default now(),
  unique (listing_id, user_id)
);

-- ---------- push ----------
create table if not exists public.push_subscriptions (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  endpoint text not null unique,
  keys jsonb not null,
  created_at timestamptz not null default now()
);

-- ---------- settings ----------
create table if not exists public.settings (
  user_id uuid primary key references auth.users(id) on delete cascade,
  resale_platform text not null default 'ebay',
  fee_pct numeric(5,2) not null default 13,
  shipping_estimates jsonb not null default
    '{"accessories":5,"tops":8,"bottoms":9,"outerwear":12,"shoes":15}'::jsonb,
  alert_threshold integer not null default 70,
  quiet_hours jsonb,                     -- {"start":"22:00","end":"07:00"} or null
  timezone text not null default 'America/Chicago',
  updated_at timestamptz not null default now()
);

-- ---------- job bookkeeping (no user data) ----------
create table if not exists public.ai_usage (
  day date primary key,
  calls integer not null default 0
);

create table if not exists public.job_runs (
  id bigserial primary key,
  started_at timestamptz not null default now(),
  finished_at timestamptz,
  runner text,
  summary jsonb
);

-- ---------- feed view (RLS of underlying tables applies) ----------
create or replace view public.feed with (security_invoker = true) as
select
  l.id, l.site, l.site_listing_id, l.search_id, l.title, l.price, l.shipping_cost,
  l.url, l.image_urls, l.size, l.seller_rating, l.seller_sales_count,
  l.listed_at, l.first_seen_at,
  s.comp_price, s.est_profit, s.discount_pct, s.signal_score, s.signals,
  s.ai_score, s.ai_reason, s.deal_score,
  sr.label as search_label, sr.user_id,
  a.action, a.created_at as action_at
from public.listings l
join public.scores s on s.listing_id = l.id
join public.searches sr on sr.id = l.search_id
left join public.actions a on a.listing_id = l.id and a.user_id = sr.user_id;

-- ---------- RLS ----------
alter table public.searches enable row level security;
alter table public.search_templates enable row level security;
alter table public.listings enable row level security;
alter table public.comps enable row level security;
alter table public.scores enable row level security;
alter table public.actions enable row level security;
alter table public.push_subscriptions enable row level security;
alter table public.settings enable row level security;
alter table public.ai_usage enable row level security;
alter table public.job_runs enable row level security;

drop policy if exists own_searches on public.searches;
create policy own_searches on public.searches for all to authenticated
  using (user_id = auth.uid()) with check (user_id = auth.uid());

drop policy if exists read_templates on public.search_templates;
create policy read_templates on public.search_templates for select to authenticated using (true);

drop policy if exists own_listings on public.listings;
create policy own_listings on public.listings for select to authenticated
  using (exists (select 1 from public.searches s where s.id = search_id and s.user_id = auth.uid()));

drop policy if exists own_comps on public.comps;
create policy own_comps on public.comps for select to authenticated
  using (exists (select 1 from public.searches s where s.id = search_id and s.user_id = auth.uid()));

drop policy if exists own_scores on public.scores;
create policy own_scores on public.scores for select to authenticated
  using (exists (select 1 from public.listings l join public.searches s on s.id = l.search_id
                 where l.id = listing_id and s.user_id = auth.uid()));

drop policy if exists own_actions on public.actions;
create policy own_actions on public.actions for all to authenticated
  using (user_id = auth.uid()) with check (user_id = auth.uid());

drop policy if exists own_push on public.push_subscriptions;
create policy own_push on public.push_subscriptions for all to authenticated
  using (user_id = auth.uid()) with check (user_id = auth.uid());

drop policy if exists own_settings on public.settings;
create policy own_settings on public.settings for all to authenticated
  using (user_id = auth.uid()) with check (user_id = auth.uid());

drop policy if exists read_runs on public.job_runs;
create policy read_runs on public.job_runs for select to authenticated using (true);

-- explicit grants (new projects may not auto-expose tables to the Data API)
grant usage on schema public to anon, authenticated, service_role;
grant select, insert, update, delete on public.searches, public.actions,
  public.push_subscriptions, public.settings to authenticated;
grant select on public.listings, public.comps, public.scores, public.search_templates,
  public.job_runs, public.feed to authenticated;
grant all on all tables in schema public to service_role;
grant usage, select on all sequences in schema public to service_role;

-- ---------- new user bootstrap: default settings + preloaded searches ----------
create or replace function public.handle_new_user() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  insert into public.settings (user_id) values (new.id) on conflict do nothing;
  insert into public.searches (user_id, label, brand, keywords, exclude_keywords, size, category, max_price, min_profit)
    select new.id, label, brand, keywords, exclude_keywords, size, category, max_price, min_profit
    from public.search_templates order by id;
  return new;
end $$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created after insert on auth.users
  for each row execute function public.handle_new_user();
