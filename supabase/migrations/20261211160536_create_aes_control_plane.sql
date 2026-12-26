-- Reconstructed from the live 234 News PostgreSQL catalog on 2026-12-26.
-- This is a source restoration only. It is not intended to be re-applied to production.
create schema if not exists aes_control;

create table if not exists aes_control.project_registry (
  project_key text primary key,
  repo_full_name text not null unique,
  backend_kind text not null default 'none'
    check (backend_kind in ('none','supabase')),
  supabase_project_ref text,
  active boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint project_registry_backend_ref_check check (
    (backend_kind = 'none' and supabase_project_ref is null)
    or (backend_kind = 'supabase' and supabase_project_ref is not null)
  )
);

create table if not exists aes_control.tasks (
  id uuid primary key default gen_random_uuid(),
  project_key text not null references aes_control.project_registry(project_key),
  repo_full_name text not null,
  objective text not null,
  user_instruction text not null,
  acceptance_criteria jsonb not null default '[]'::jsonb,
  status text not null default 'queued'
    check (status in ('queued','planning','running','retry_wait','needs_input','completed','failed','cancelled')),
  priority smallint not null default 100,
  source text not null default 'chatgpt_project',
  source_conversation text,
  requested_by text not null default 'project_owner',
  idempotency_key text unique,
  branch_name text,
  attempt_count integer not null default 0 check (attempt_count >= 0),
  max_attempts integer not null default 8 check (max_attempts > 0),
  lease_token uuid,
  lease_expires_at timestamptz,
  checkpoint jsonb not null default '{}'::jsonb,
  result_summary text,
  last_error text,
  commit_sha text,
  pull_request_url text,
  queued_at timestamptz not null default now(),
  started_at timestamptz,
  completed_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists aes_control.execution_runs (
  id uuid primary key default gen_random_uuid(),
  task_id uuid not null references aes_control.tasks(id) on delete cascade,
  attempt_number integer not null check (attempt_number > 0),
  status text not null default 'queued'
    check (status in ('queued','in_progress','success','failure','cancelled','timed_out')),
  github_run_id bigint unique,
  github_run_url text,
  worker_version text,
  branch_name text,
  checkpoint jsonb not null default '{}'::jsonb,
  commit_sha text,
  pull_request_url text,
  summary text,
  error text,
  started_at timestamptz,
  completed_at timestamptz,
  created_at timestamptz not null default now(),
  unique (task_id, attempt_number)
);

create table if not exists aes_control.task_events (
  id bigint generated always as identity primary key,
  task_id uuid not null references aes_control.tasks(id) on delete cascade,
  run_id uuid references aes_control.execution_runs(id) on delete set null,
  event_type text not null,
  message text not null,
  payload jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create table if not exists aes_control.task_artifacts (
  id uuid primary key default gen_random_uuid(),
  task_id uuid not null references aes_control.tasks(id) on delete cascade,
  run_id uuid references aes_control.execution_runs(id) on delete set null,
  artifact_type text not null,
  name text not null,
  uri text,
  checksum_sha256 text,
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create index if not exists tasks_project_created_idx
  on aes_control.tasks(project_key, created_at desc);
create index if not exists tasks_status_priority_queued_idx
  on aes_control.tasks(status, priority, queued_at);
create index if not exists execution_runs_task_created_idx
  on aes_control.execution_runs(task_id, created_at desc);
create index if not exists task_events_task_created_idx
  on aes_control.task_events(task_id, created_at);
create index if not exists task_artifacts_task_created_idx
  on aes_control.task_artifacts(task_id, created_at desc);

alter table aes_control.project_registry enable row level security;
alter table aes_control.tasks enable row level security;
alter table aes_control.execution_runs enable row level security;
alter table aes_control.task_events enable row level security;
alter table aes_control.task_artifacts enable row level security;

revoke all on schema aes_control from public, anon, authenticated;
grant usage on schema aes_control to service_role;
grant all privileges on all tables in schema aes_control to service_role;
grant usage, select on all sequences in schema aes_control to service_role;
alter default privileges for role postgres in schema aes_control
  grant all privileges on tables to service_role;
alter default privileges for role postgres in schema aes_control
  grant usage, select on sequences to service_role;

insert into aes_control.project_registry
  (project_key, repo_full_name, backend_kind, supabase_project_ref, active)
values
  ('234_news','28royalpapi/234-News','supabase','wracxqavqktpqwidwuih',true),
  ('aes','28royalpapi/autonomous-engineering-system','none',null,true),
  ('aster','28royalpapi/ASTER','none',null,true),
  ('next3d','28royalpapi/Next3D','none',null,true)
on conflict (project_key) do update set
  repo_full_name=excluded.repo_full_name,
  backend_kind=excluded.backend_kind,
  supabase_project_ref=excluded.supabase_project_ref,
  active=excluded.active,
  updated_at=now();
