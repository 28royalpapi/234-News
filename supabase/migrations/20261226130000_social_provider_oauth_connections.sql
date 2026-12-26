-- Server-side OAuth token storage for YouTube, Facebook Pages, Instagram Professional and TikTok.
-- Provider tokens are encrypted by the application with BROADCAST_SECRETS_KEY.
-- RLS is enabled with no anon/authenticated policies; only the server database role may access rows.

create table if not exists public.social_oauth_states (
    state_hash text primary key,
    provider text not null check (provider in ('youtube','facebook','instagram','tiktok')),
    redirect_uri text not null,
    requested_by text not null,
    expires_at timestamptz not null,
    created_at timestamptz not null default now(),
    constraint social_oauth_state_hash_length check (length(state_hash) = 64)
);

create index if not exists ix_social_oauth_states_expires_at
    on public.social_oauth_states (expires_at);

create table if not exists public.social_provider_connections (
    id text primary key default gen_random_uuid()::text,
    provider text not null check (provider in ('youtube','facebook','instagram','tiktok')),
    account_id text not null,
    account_name text not null default '',
    encrypted_access_token text not null,
    encrypted_refresh_token text,
    token_expires_at timestamptz,
    scopes jsonb not null default '[]'::jsonb,
    provider_metadata jsonb not null default '{}'::jsonb,
    status text not null default 'connected'
        check (status in ('connected','expired','revoked','needs_reauth')),
    selected boolean not null default false,
    connected_by text not null default '234 News administrator',
    connected_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint uq_social_provider_account unique (provider, account_id)
);

create index if not exists ix_social_provider_connection_selected
    on public.social_provider_connections (provider, status, selected);

alter table public.social_oauth_states enable row level security;
alter table public.social_provider_connections enable row level security;
