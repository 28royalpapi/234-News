alter table public.source_observations
  add column if not exists publication_timestamp_precision varchar(16) not null default 'timestamp';

do $constraint$
begin
  if not exists (
    select 1 from pg_constraint
    where conname='source_observations_publication_precision_check'
      and conrelid='public.source_observations'::regclass
  ) then
    alter table public.source_observations
      add constraint source_observations_publication_precision_check
      check (publication_timestamp_precision in ('timestamp','date','month','year','unknown'));
  end if;
end;
$constraint$;

update public.source_observations
set publication_timestamp_precision='date',
    freshness_window_minutes=5760,
    freshness_classification=case
      when published_at is null then 'timestamp_unknown'
      when published_at > now() + interval '5 minutes' then 'future_timestamp_review'
      when now()-published_at > interval '96 hours' then 'stale'
      else 'recent_as_of_source_timestamp'
    end
where source_url like 'https://www.cbn.gov.ng/api/%';
