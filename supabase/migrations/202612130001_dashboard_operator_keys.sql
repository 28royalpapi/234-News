create table if not exists public.dashboard_operator_keys (
  id uuid primary key default gen_random_uuid(),
  key_name text not null,
  key_hash char(64) not null,
  active boolean not null default true,
  created_at timestamptz not null default now(),
  last_used_at timestamptz
);

create unique index if not exists dashboard_operator_keys_active_name
  on public.dashboard_operator_keys(key_name) where active = true;

alter table public.dashboard_operator_keys enable row level security;
revoke all on table public.dashboard_operator_keys from anon, authenticated;
grant all on table public.dashboard_operator_keys to service_role;
