alter table public.source_observations
  add column if not exists freshness_classification varchar(40) not null default 'timestamp_unknown';

update public.source_observations observation
set freshness_classification = case
  when published_at is null then 'timestamp_unknown'
  when published_at > now() + interval '5 minutes' then 'future_timestamp_review'
  when reported_delay_minutes > 0 then 'delayed'
  when published_at < now() - make_interval(mins => freshness_window_minutes) then 'stale'
  else 'recent_as_of_source_timestamp'
end;
