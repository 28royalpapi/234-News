-- Reconstructed service-role-only worker RPCs from the live catalog.
create or replace function public.aes_worker_claim(
  p_worker_version text default '0.1.0',
  p_lease_minutes integer default 60
) returns jsonb
language sql set search_path = ''
as $function$
  select aes_control.claim_next_task(p_worker_version,p_lease_minutes);
$function$;

create or replace function public.aes_worker_complete(
  p_task_id uuid,p_run_id uuid,p_lease_token uuid,
  p_summary text,p_branch_name text,p_commit_sha text,
  p_pull_request_url text default null
) returns jsonb
language plpgsql
set search_path = ''
as $function$
declare v_id uuid;
begin
  update aes_control.tasks
  set status='completed',
      branch_name=coalesce(nullif(p_branch_name,''),branch_name),
      commit_sha=p_commit_sha,pull_request_url=p_pull_request_url,
      result_summary=left(p_summary,12000),lease_token=null,lease_expires_at=null,
      completed_at=now(),updated_at=now()
  where id=p_task_id and lease_token=p_lease_token and status='running'
  returning id into v_id;
  if v_id is null then raise exception 'AES task lease is invalid; completion rejected'; end if;

  update aes_control.execution_runs
  set status='success',branch_name=coalesce(nullif(p_branch_name,''),branch_name),
      commit_sha=p_commit_sha,pull_request_url=p_pull_request_url,
      summary=left(p_summary,12000),completed_at=now()
  where id=p_run_id and task_id=p_task_id and status='in_progress';

  insert into aes_control.task_events(task_id,run_id,event_type,message,payload)
  values(p_task_id,p_run_id,'completed','Task completed and pushed to a GitHub branch.',
    jsonb_build_object('branch_name',p_branch_name,'commit_sha',p_commit_sha,'pull_request_url',p_pull_request_url));

  return jsonb_build_object('ok',true,'task_id',p_task_id,'commit_sha',p_commit_sha,'pull_request_url',p_pull_request_url);
end;
$function$;

create or replace function public.aes_worker_fail(
  p_task_id uuid,p_run_id uuid,p_lease_token uuid,
  p_error text,p_retryable boolean default true
) returns jsonb
language plpgsql
set search_path = ''
as $function$
declare v_status text; v_attempt integer; v_limit integer; v_retry_minutes integer;
begin
  select attempt_count,max_attempts into v_attempt,v_limit
  from aes_control.tasks
  where id=p_task_id and lease_token=p_lease_token and status='running'
  for update;
  if v_attempt is null then raise exception 'AES task lease is invalid; failure update rejected'; end if;

  v_status:=case when p_retryable and v_attempt < v_limit then 'queued' else 'failed' end;
  v_retry_minutes:=least(60,greatest(2,power(2,least(v_attempt,6))::integer));

  update aes_control.tasks
  set status=v_status,last_error=left(p_error,12000),lease_token=null,lease_expires_at=null,
      queued_at=case when v_status='queued' then now()+make_interval(mins=>v_retry_minutes) else queued_at end,
      completed_at=case when v_status='failed' then now() else null end,updated_at=now()
  where id=p_task_id;

  update aes_control.execution_runs
  set status='failure',error=left(p_error,12000),completed_at=now()
  where id=p_run_id and task_id=p_task_id and status='in_progress';

  insert into aes_control.task_events(task_id,run_id,event_type,message,payload)
  values(p_task_id,p_run_id,case when v_status='queued' then 'retry_queued' else 'failed' end,
    left(p_error,1000),
    jsonb_build_object('retryable',p_retryable,'next_status',v_status,
      'retry_after_minutes',case when v_status='queued' then v_retry_minutes else null end,
      'attempt_count',v_attempt,'max_attempts',v_limit));

  return jsonb_build_object('ok',true,'status',v_status,'attempt_count',v_attempt,
    'max_attempts',v_limit,'retry_after_minutes',case when v_status='queued' then v_retry_minutes else null end);
end;
$function$;

create or replace function public.aes_worker_heartbeat(
  p_task_id uuid,p_run_id uuid,p_lease_token uuid,
  p_branch_name text default null,p_checkpoint jsonb default '{}'::jsonb,
  p_message text default null,p_lease_minutes integer default 60
) returns jsonb
language plpgsql
set search_path = ''
as $function$
declare v_task_id uuid;
begin
  update aes_control.tasks
  set lease_expires_at=now()+make_interval(mins=>greatest(5,least(p_lease_minutes,180))),
      branch_name=coalesce(nullif(p_branch_name,''),branch_name),
      checkpoint=coalesce(p_checkpoint,checkpoint),updated_at=now()
  where id=p_task_id and lease_token=p_lease_token and status='running' and lease_expires_at>now()
  returning id into v_task_id;
  if v_task_id is null then raise exception 'AES task lease is invalid or expired'; end if;

  update aes_control.execution_runs
  set branch_name=coalesce(nullif(p_branch_name,''),branch_name),
      checkpoint=coalesce(p_checkpoint,checkpoint)
  where id=p_run_id and task_id=p_task_id and status='in_progress';

  if p_message is not null and length(trim(p_message))>0 then
    insert into aes_control.task_events(task_id,run_id,event_type,message,payload)
    values(p_task_id,p_run_id,'checkpoint',left(p_message,1000),coalesce(p_checkpoint,'{}'::jsonb));
  end if;

  return jsonb_build_object('ok',true,'lease_expires_at',
    now()+make_interval(mins=>greatest(5,least(p_lease_minutes,180))));
end;
$function$;

revoke all on function public.aes_worker_claim(text,integer) from public,anon,authenticated;
revoke all on function public.aes_worker_complete(uuid,uuid,uuid,text,text,text,text) from public,anon,authenticated;
revoke all on function public.aes_worker_fail(uuid,uuid,uuid,text,boolean) from public,anon,authenticated;
revoke all on function public.aes_worker_heartbeat(uuid,uuid,uuid,text,jsonb,text,integer) from public,anon,authenticated;
grant execute on function public.aes_worker_claim(text,integer) to service_role;
grant execute on function public.aes_worker_complete(uuid,uuid,uuid,text,text,text,text) to service_role;
grant execute on function public.aes_worker_fail(uuid,uuid,uuid,text,boolean) to service_role;
grant execute on function public.aes_worker_heartbeat(uuid,uuid,uuid,text,jsonb,text,integer) to service_role;
