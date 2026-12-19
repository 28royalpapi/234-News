-- Automatically activate a confirmed interview's prepared fallback after its grace
-- period, but only after every invited guest is absent/disconnected and a real
-- meeting room has existed. This function deliberately performs no recording.
create or replace function public.activate_due_interview_fallbacks()
returns integer
language plpgsql
security definer
set search_path = pg_catalog, public, pg_temp
as $function$
declare
  v_activated integer := 0;
begin
  with eligible as materialized (
    select pf.id as fallback_id, pf.interview_id, mr.id as meeting_room_id
    from public.programme_fallbacks pf
    join public.interviews i on i.id = pf.interview_id
    join lateral (
      select m.id
      from public.meeting_rooms m
      where m.interview_id = i.id and m.status in ('ready', 'active')
      order by m.created_at desc
      limit 1
    ) mr on true
    where pf.status = 'prepared'
      and i.confirmed_start_at is not null
      and i.editorial_approved is true
      and i.status in ('confirmed', 'waiting_for_guest', 'guest_joined', 'guest_disconnected')
      and exists (
        select 1 from public.meeting_participants mp
        where mp.meeting_room_id = mr.id and mp.participant_role = 'guest'
      )
      -- For panels, wait while at least one guest is still connected.
      and not exists (
        select 1 from public.meeting_participants mp
        where mp.meeting_room_id = mr.id
          and mp.participant_role = 'guest'
          and mp.joined_at is not null and mp.left_at is null
      )
      -- No-shows get the grace after scheduled start. Disconnected guests get
      -- the grace after their last departure, never before start + grace.
      and greatest(
        i.confirmed_start_at,
        coalesce(
          (
            select max(mp.left_at)
            from public.meeting_participants mp
            where mp.meeting_room_id = mr.id
              and mp.participant_role = 'guest'
              and mp.joined_at is not null
          ),
          i.confirmed_start_at
        )
      ) + pg_catalog.make_interval(mins => greatest(pf.trigger_after_minutes, 1))
        <= pg_catalog.clock_timestamp()
    order by pf.created_at
    for update of pf skip locked
  ),
  activated as (
    update public.programme_fallbacks pf
    set status = 'activated',
        activated_at = pg_catalog.clock_timestamp()
    from eligible e
    where pf.id = e.fallback_id and pf.status = 'prepared'
    returning pf.id as fallback_id, pf.interview_id, e.meeting_room_id
  ),
  updated_interviews as (
    update public.interviews i
    set status = 'fallback_activated',
        attendance_status = 'absent',
        updated_at = pg_catalog.clock_timestamp()
    from activated a
    where i.id = a.interview_id
    returning i.id
  ),
  ended_rooms as (
    update public.meeting_rooms m
    set status = 'ended',
        ended_at = coalesce(m.ended_at, pg_catalog.clock_timestamp())
    from activated a
    where m.id = a.meeting_room_id and m.status in ('ready', 'active')
    returning m.id
  ),
  revoked_guest_links as (
    update public.meeting_room_guest_access access
    set revoked_at = coalesce(access.revoked_at, pg_catalog.clock_timestamp())
    from activated a
    where access.meeting_room_id = a.meeting_room_id and access.revoked_at is null
    returning access.id
  ),
  audit_events as (
    insert into public.meeting_events
      (id, meeting_room_id, event_type, event_payload, occurred_at)
    select
      gen_random_uuid()::text,
      a.meeting_room_id,
      'programme_fallback_automatically_activated',
      jsonb_build_object(
        'fallback_id', a.fallback_id,
        'interview_id', a.interview_id,
        'triggered_by', '234-news-interview-fallback-scheduler',
        'reason', 'confirmed interview grace period elapsed with no connected guest'
      ),
      pg_catalog.clock_timestamp()
    from activated a
    returning id
  )
  select count(*)::integer into v_activated from activated;

  return v_activated;
end;
$function$;

revoke all on function public.activate_due_interview_fallbacks() from public, anon, authenticated;
grant execute on function public.activate_due_interview_fallbacks() to service_role;

-- Keep the interview lifecycle scheduler separate from the existing newsroom
-- research worker. Registration is idempotent by the cron job name.
do $scheduler$
begin
  if not exists (
    select 1 from cron.job
    where jobname = '234-news-interview-fallbacks'
  ) then
    perform cron.schedule(
      '234-news-interview-fallbacks',
      '* * * * *',
      'select public.activate_due_interview_fallbacks();'
    );
  end if;
end;
$scheduler$;
