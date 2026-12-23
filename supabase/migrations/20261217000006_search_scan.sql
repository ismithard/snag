-- What the last scan saw for each search, so the Searches screen can say why a search finds nothing
-- (nothing listed under the max price, or nothing in the size, or nothing cheap enough to flip).
alter table public.searches add column if not exists last_scan jsonb;
