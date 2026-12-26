-- Reconstructed from live pg_proc definitions. Service-role only.
create or replace function aes_control.enqueue_task(
  p_project_key text,
  p_objective text,
  p_user_instruction text,
  p_acceptance_criteria jsonb default '[]'::jsonb,
  p_source_conversation text default null,
  p_idempotency_key text default null,
  p_priority smallint default 100
) returns uuid
language plpgsql
set search_path = ''
as $function$
declare
  v_project aes_control.project_registry%rowtype;
  v_task_id uuid;
begin
  if coalesce(length(trim(p_objective)), 0) = 0 then
    raise exception 'Task objective is required';
  end if;
  if coalesce(length(trim(p_user_instruction)), 0) = 0 then
    raise exception 'Task instruction is required';
  end if;
  if jsonb_typeof(coalesce(p_acceptance_criteria, '[]'::jsonb)) <> 'array' then
    raise exception 'Acceptance criteria must be a JSON array';
  end if;
  if p_priority < 0 or p_priority > 1000 then
    raise exception 'Priority must be between 0 and 1000';
  end if;

  select * into v_project
  from aes_control.project_registry
  where project_key = lower(trim(p_project_key)) and active = true;

  if not found then
    raise exception 'Unknown or inactive AES project: %', p_project_key;
  end if;

  if p_idempotency_key is not null then
    select id into v_task_id
    from aes_control.tasks
    where idempotency_key = p_idempotency_key;
    if found then return v_task_id; end if;
  end if;

  insert into aes_control.tasks (
    project_key, repo_full_name, objective, user_instruction,
    acceptance_criteria, priority, source, source_conversation, idempotency_key
  ) values (
    v_project.project_key, v_project.repo_full_name, trim(p_objective),
    p_user_instruction, coalesce(p_acceptance_criteria, '[]'::jsonb),
    coalesce(p_priority, 100), 'chatgpt_project', p_source_conversation,
    p_idempotency_key
  )
  on conflict (idempotency_key) do nothing
  returning id into v_task_id;

  if v_task_id is null and p_idempotency_key is not null then
    select id into v_task_id
    from aes_control.tasks where idempotency_key = p_idempotency_key;
  end if;
  if v_task_id is null then raise exception 'Unable to create AES task'; end if;

  insert into aes_control.task_events(task_id,event_type,message,payload)
  values (
    v_task_id,'queued','Task accepted into the AES queue.',
    jsonb_build_object('project_key',v_project.project_key,
                       'repo_full_name',v_project.repo_full_name,
                       'source','chatgpt_project')
  );
  return v_task_id;
end;
$function$;

create or replace function aes_control.get_project_status(
  p_project_key text,
  p_limit integer default 10
) returns jsonb
language plpgsql
stable
set search_path = ''
as $function$
declare
  v_project aes_control.project_registry%rowtype;
  v_result jsonb;
begin
  select * into v_project from aes_control.project_registry
  where project_key = lower(trim(p_project_key));
  if not found then raise exception 'Unknown AES project: %', p_project_key; end if;

  select jsonb_build_object(
    'project_key',v_project.project_key,
    'repo_full_name',v_project.repo_full_name,
    'backend_kind',v_project.backend_kind,
    'supabase_project_ref',v_project.supabase_project_ref,
    'active',v_project.active,
    'tasks',coalesce((
      select jsonb_agg(jsonb_build_object(
        'id',t.id,'objective',t.objective,'status',t.status,'priority',t.priority,
        'attempt_count',t.attempt_count,'max_attempts',t.max_attempts,
        'branch_name',t.branch_name,'commit_sha',t.commit_sha,
        'pull_request_url',t.pull_request_url,'result_summary',t.result_summary,
        'last_error',t.last_error,'queued_at',t.queued_at,'started_at',t.started_at,
        'completed_at',t.completed_at,'updated_at',t.updated_at
      ) order by t.created_at desc)
      from (
        select * from aes_control.tasks
        where project_key=v_project.project_key
        order by created_at desc limit greatest(1,least(coalesce(p_limit,10),50))
      ) t
    ),'[]'::jsonb)
  ) into v_result;
  return v_result;
end;
$function$;

create or replace function public.aes_chat_enqueue(
  p_project_key text,p_objective text,p_user_instruction text,
  p_acceptance_criteria jsonb default '[]'::jsonb,
  p_source_conversation text default null,
  p_idempotency_key text default null,
  p_priority smallint default 50
) returns uuid
language sql set search_path = ''
as $function$
  select aes_control.enqueue_task(
    p_project_key,p_objective,p_user_instruction,p_acceptance_criteria,
    p_source_conversation,p_idempotency_key,p_priority
  );
$function$;

create or replace function public.aes_chat_status(p_project_key text,p_limit integer default 10)
returns jsonb language sql set search_path = ''
as $function$
  select aes_control.get_project_status(p_project_key,p_limit);
$function$;

create or replace function public.aes_worker_status(p_project_key text,p_limit integer default 10)
returns jsonb language sql set search_path = ''
as $function$
  select aes_control.get_project_status(p_project_key,p_limit);
$function$;

revoke all on function public.aes_chat_enqueue(text,text,text,jsonb,text,text,smallint) from public,anon,authenticated;
revoke all on function public.aes_chat_status(text,integer) from public,anon,authenticated;
revoke all on function public.aes_worker_status(text,integer) from public,anon,authenticated;
grant execute on function public.aes_chat_enqueue(text,text,text,jsonb,text,text,smallint) to service_role;
grant execute on function public.aes_chat_status(text,integer) to service_role;
grant execute on function public.aes_worker_status(text,integer) to service_role;


revoke all on function aes_control.enqueue_task(text,text,text,jsonb,text,text,smallint) from public,anon,authenticated;
revoke all on function aes_control.get_project_status(text,integer) from public,anon,authenticated;
grant execute on function aes_control.enqueue_task(text,text,text,jsonb,text,text,smallint) to service_role;
grant execute on function aes_control.get_project_status(text,integer) to service_role;
