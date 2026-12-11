-- Cloud-side worker lease, durable task claiming and one-minute Supabase Cron trigger.
-- Requires the self-hosted newsroom tables from 202612090001_initial_newsroom.sql.

create extension if not exists pg_cron;
create extension if not exists pg_net;
create extension if not exists pgcrypto with schema extensions;

create table if not exists public.newsroom_worker_runs (
  id uuid primary key default gen_random_uuid(),
  started_at timestamptz not null default now(),
  completed_at timestamptz,
  status varchar(32) not null default 'running',
  tasks_claimed integer not null default 0,
  tasks_completed integer not null default 0,
  tasks_failed integer not null default 0,
  sources_attempted integer not null default 0,
  articles_saved integer not null default 0,
  findings_created integer not null default 0,
  briefs_written integer not null default 0,
  visual_assets_saved integer not null default 0,
  rundowns_created integer not null default 0,
  archives_created integer not null default 0,
  error text,
  created_at timestamptz not null default now()
);

create index if not exists ix_newsroom_worker_runs_started_at
  on public.newsroom_worker_runs(started_at desc);

alter table public.newsroom_worker_runs enable row level security;
revoke all on table public.newsroom_worker_runs from anon, authenticated;
grant all on table public.newsroom_worker_runs to service_role;

create index if not exists ix_research_tasks_claim_queue
  on public.research_tasks(status, scheduled_at, stage);

do $$
begin
  if not exists (
    select 1 from vault.secrets where name = '234_newsroom_worker_secret'
  ) then
    perform vault.create_secret(
      encode(extensions.gen_random_bytes(32), 'hex'),
      '234_newsroom_worker_secret',
      'Private caller authentication for the 234 News autonomous Supabase Edge worker.'
    );
  end if;
end
$$;

create or replace function public.verify_newsroom_worker_secret(p_candidate text)
returns boolean
language sql
stable
security definer
set search_path = pg_catalog, vault
as $$
  select coalesce(
    exists (
      select 1
      from vault.decrypted_secrets
      where name = '234_newsroom_worker_secret'
        and decrypted_secret = p_candidate
    ),
    false
  );
$$;

revoke all on function public.verify_newsroom_worker_secret(text) from public, anon, authenticated;
grant execute on function public.verify_newsroom_worker_secret(text) to service_role;

create or replace function public.claim_newsroom_tasks(p_limit integer default 3)
returns setof public.research_tasks
language plpgsql
security definer
set search_path = public, pg_catalog
as $$
begin
  -- Recover work abandoned by a crashed invocation. Attempts are bounded.
  update public.research_tasks task
  set
    status = case when task.attempts < 3 then 'retry' else 'failed' end,
    scheduled_at = case
      when task.attempts < 3 then now() + make_interval(mins => (2 ^ greatest(1, task.attempts))::integer)
      else task.scheduled_at
    end,
    completed_at = case when task.attempts < 3 then null else now() end,
    last_error = concat_ws(E'\n', nullif(task.last_error, ''), 'Recovered after an autonomous worker lease expired.')
  where task.status = 'running'
    and task.started_at < now() - interval '15 minutes';

  -- Never replay pre-broadcast work for a programme that ended hours ago.
  -- Its AFTER_BROADCAST task is retained to create the archive snapshot.
  update public.research_tasks task
  set
    status = 'skipped',
    completed_at = now(),
    last_error = 'Skipped stale research checkpoint after programme end; archive task retained.'
  from public.programme_occurrences occurrence
  where task.occurrence_id = occurrence.id
    and task.status in ('queued', 'retry')
    and task.stage <> 'AFTER_BROADCAST'
    and occurrence.end_at < now() - interval '2 hours';

  return query
  with picked as (
    select task.id
    from public.research_tasks task
    where task.status in ('queued', 'retry')
      and task.scheduled_at <= now()
    order by
      case when task.stage = 'BREAKING_NEWS_OVERRIDE' then 0 else 1 end,
      task.scheduled_at asc,
      task.id asc
    for update skip locked
    limit greatest(1, least(coalesce(p_limit, 3), 3))
  )
  update public.research_tasks task
  set
    status = 'running',
    started_at = now(),
    completed_at = null,
    attempts = task.attempts + 1,
    last_error = null
  from picked
  where task.id = picked.id
  returning task.*;
end;
$$;

revoke all on function public.claim_newsroom_tasks(integer) from public, anon, authenticated;
grant execute on function public.claim_newsroom_tasks(integer) to service_role;

create or replace function public.schedule_newsroom_worker()
returns bigint
language plpgsql
security definer
set search_path = public, pg_catalog, vault, cron
as $$
declare
  project_url text;
  api_key text;
  secret_token text;
  existing_job bigint;
  new_job bigint;
begin
  select decrypted_secret into project_url
  from vault.decrypted_secrets
  where name = '234_newsroom_project_url';

  select decrypted_secret into api_key
  from vault.decrypted_secrets
  where name = '234_newsroom_publishable_key';

  select decrypted_secret into secret_token
  from vault.decrypted_secrets
  where name = '234_newsroom_worker_secret';

  if coalesce(project_url, '') = '' or coalesce(api_key, '') = '' or coalesce(secret_token, '') = '' then
    raise exception '234 News worker Vault values are incomplete';
  end if;

  select jobid into existing_job
  from cron.job
  where jobname = '234-newsroom-autonomous-worker';

  if existing_job is not null then
    perform cron.unschedule(existing_job);
  end if;

  select cron.schedule(
    '234-newsroom-autonomous-worker',
    '* * * * *',
    $job$
      select net.http_post(
        url := (
          select decrypted_secret
          from vault.decrypted_secrets
          where name = '234_newsroom_project_url'
        ) || '/functions/v1/newsroom-worker',
        headers := jsonb_build_object(
          'Content-Type', 'application/json',
          'apikey', (
            select decrypted_secret
            from vault.decrypted_secrets
            where name = '234_newsroom_publishable_key'
          ),
          'x-newsroom-worker-secret', (
            select decrypted_secret
            from vault.decrypted_secrets
            where name = '234_newsroom_worker_secret'
          )
        ),
        body := jsonb_build_object(
          'trigger', 'pg_cron',
          'requested_at', now()
        ),
        timeout_milliseconds := 55000
      ) as request_id;
    $job$
  ) into new_job;

  return new_job;
end;
$$;

revoke all on function public.schedule_newsroom_worker() from public, anon, authenticated;
grant execute on function public.schedule_newsroom_worker() to service_role;
