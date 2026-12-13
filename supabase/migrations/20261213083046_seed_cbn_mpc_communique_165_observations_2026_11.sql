do $precheck$
begin
  if not exists (
    select 1 from public.sources
    where name='Central Bank of Nigeria'
      and authority_level='primary'
      and source_type='regulator'
      and active=true
  ) then
    raise exception 'Active primary Central Bank of Nigeria source is required for this observation import.';
  end if;
end;
$precheck$;

insert into public.source_observations
  (id,source_id,metric_name,value_text,unit,reference_period,source_url,published_at,retrieved_at,
   verified_at,freshness_window_minutes,reported_delay_minutes,freshness_classification,
   publication_timestamp_precision,ingestion_method)
select
  md5('cbn-mpc-165-2026-11|'||v.metric_name||'|'||v.reference_period)::uuid::text,
  s.id,
  v.metric_name,v.value_text,v.unit,v.reference_period,
  'https://www.cbn.gov.ng/Out/2026/CCD/MPC%20Communique%20No%20165%20of%20November%202026.pdf',
  '2026-11-24 00:00:00+00'::timestamptz,now(),null,43200,0,
  case when now()-'2026-11-24 00:00:00+00'::timestamptz > interval '30 days'
       then 'stale' else 'recent_as_of_source_timestamp' end,
  'date','manual_source_import'
from public.sources s
cross join (values
  ('headline_inflation','14.06','%','October 2026'),
  ('core_inflation','10.78','%','October 2026'),
  ('food_inflation','19.13','%','October 2026'),
  ('composite_pmi','53.2','index points','October 2026'),
  ('external_reserves_usd','54.02','USD billion','As of 2026-11-17'),
  ('external_reserves_import_coverage_months','10.26','months','As of 2026-11-17'),
  ('monetary_policy_rate','23.00','%','2026-11-24')
) as v(metric_name,value_text,unit,reference_period)
where s.name='Central Bank of Nigeria'
  and s.authority_level='primary'
  and s.source_type='regulator'
  and s.active=true
on conflict (id) do nothing;
