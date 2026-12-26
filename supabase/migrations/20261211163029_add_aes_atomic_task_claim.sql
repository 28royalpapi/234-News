-- Reconstructed atomic task-claim RPC with expired-lease recovery.
create or replace function aes_control.claim_next_task(
  p_worker_version text default '0.1.0',
  p_lease_minutes integer default 60
) returns jsonb
language plpgsql
security definer
set search_path = ''
as $function$
declare
  v_task aes_control.tasks%rowtype;
  v_expired aes_control.tasks%rowtype;
  v_run_id uuid;
  v_token uuid := gen_random_uuid();
begin
  for v_expired in
    select * from aes_control.tasks
    where status='running' and lease_expires_at is not null and lease_expires_at < now()
    for update skip locked
  loop
    update aes_control.execution_runs
      set status='timed_out',
          error='Worker lease expired; task will resume from its Git branch/checkpoint.',
          completed_at=now()
    where task_id=v_expired.id and status='in_progress' and completed_at is null;

    update aes_control.tasks
      set status=case when attempt_count < max_attempts then 'queued' else 'failed' end,
          lease_token=null,lease_expires_at=null,queued_at=now(),
          completed_at=case when attempt_count < max_attempts then null else now() end,
          updated_at=now(),
          last_error='Worker lease expired; task returned to queue for checkpoint recovery.'
    where id=v_expired.id;

    insert into aes_control.task_events(task_id,event_type,message,payload)
    values (v_expired.id,'lease_expired',
      'Worker lease expired. The task was re-queued for checkpoint recovery.',
      jsonb_build_object('attempt_count',v_expired.attempt_count,'branch_name',v_expired.branch_name));
  end loop;

  select * into v_task from aes_control.tasks
  where status='queued' and queued_at <= now() and attempt_count < max_attempts
  order by priority asc,queued_at asc
  for update skip locked limit 1;

  if not found then return null; end if;

  update aes_control.tasks
    set status='running',attempt_count=attempt_count+1,lease_token=v_token,
        lease_expires_at=now()+make_interval(mins=>greatest(5,least(p_lease_minutes,180))),
        started_at=coalesce(started_at,now()),updated_at=now()
  where id=v_task.id returning * into v_task;

  insert into aes_control.execution_runs(task_id,attempt_number,status,worker_version,branch_name,checkpoint,started_at)
  values(v_task.id,v_task.attempt_count,'in_progress',p_worker_version,v_task.branch_name,v_task.checkpoint,now())
  returning id into v_run_id;

  insert into aes_control.task_events(task_id,run_id,event_type,message,payload)
  values(v_task.id,v_run_id,'claimed','AES cloud worker claimed task.',
    jsonb_build_object('attempt',v_task.attempt_count,'worker_version',p_worker_version));

  return jsonb_build_object(
    'task_id',v_task.id,'run_id',v_run_id,'lease_token',v_token,
    'project_key',v_task.project_key,'repo_full_name',v_task.repo_full_name,
    'objective',v_task.objective,'user_instruction',v_task.user_instruction,
    'acceptance_criteria',v_task.acceptance_criteria,
    'attempt_count',v_task.attempt_count,'max_attempts',v_task.max_attempts,
    'branch_name',v_task.branch_name,'checkpoint',v_task.checkpoint
  );
end;
$function$;


revoke all on function aes_control.claim_next_task(text,integer) from public,anon,authenticated;
grant execute on function aes_control.claim_next_task(text,integer) to service_role;
