alter table public.source_observations
  add column if not exists ingestion_method varchar(32) not null default 'unknown';

do $method_check$
begin
  if not exists (
    select 1 from pg_constraint
    where conname='source_observations_ingestion_method_check'
      and conrelid='public.source_observations'::regclass
  ) then
    alter table public.source_observations
      add constraint source_observations_ingestion_method_check
      check (ingestion_method in (
        'official_api_feed',
        'article_extraction',
        'manual_source_import',
        'editorial_entry',
        'unknown'
      ));
  end if;
end;
$method_check$;

update public.source_observations
set ingestion_method='official_api_feed'
where source_url like 'https://www.cbn.gov.ng/api/%'
  and ingestion_method='unknown';
