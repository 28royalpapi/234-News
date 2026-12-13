alter table public.source_observation_feed_state
  add column if not exists poll_interval_minutes integer not null default 60;

do $interval_check$
begin
  if not exists (
    select 1 from pg_constraint
    where conname='source_observation_feed_state_poll_interval_check'
      and conrelid='public.source_observation_feed_state'::regclass
  ) then
    alter table public.source_observation_feed_state
      add constraint source_observation_feed_state_poll_interval_check
      check (poll_interval_minutes between 15 and 10080);
  end if;
end;
$interval_check$;

update public.source_observation_feed_state
set poll_interval_minutes=60
where feed_key like 'cbn_%'
  and poll_interval_minutes <> 60;
