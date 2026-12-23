-- Sunday-evening recap push: remember when the last one went so a user gets at most one a week.
alter table public.settings add column if not exists last_recap_at timestamptz;
