-- Final public chat defaults and retry/lease RPC wrappers, reconstructed from catalog.
create or replace function public.aes_chat_enqueue(
  p_project_key text,p_objective text,p_user_instruction text,
  p_acceptance_criteria jsonb default '[]'::jsonb,
  p_source_conversation text default null,
  p_idempotency_key text default null,
  p_priority smallint default 50
) returns uuid
language sql
set search_path = ''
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
