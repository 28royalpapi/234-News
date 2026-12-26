create table if not exists public.ops_incidents (
 id varchar(36) primary key,
 service varchar(80) not null,
 incident_type varchar(80) not null,
 severity varchar(20) not null default 'warning' check (severity in ('info','warning','critical')),
 status varchar(24) not null default 'open' check (status in ('open','monitoring','resolved','escalated')),
 message text not null,
 recovery_action varchar(80) not null default 'none',
 container_id varchar(120),
 restart_count integer not null default 0 check (restart_count >= 0),
 observed_at timestamptz not null default now(),
 resolved_at timestamptz,
 resolution_note text,
 metadata_json jsonb not null default '{}'::jsonb,
 created_at timestamptz not null default now()
);
create index if not exists ix_ops_incidents_status_created on public.ops_incidents(status,created_at desc);
alter table public.ops_incidents enable row level security;
revoke all on public.ops_incidents from anon, authenticated;