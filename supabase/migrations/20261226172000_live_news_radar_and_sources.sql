-- Live, Nigeria-first news radar support.
-- Urgency determines research attention and ordering only; it never verifies or publishes a story.
alter table public.newsroom_worker_runs
  add column if not exists news_radar_sources_checked integer not null default 0,
  add column if not exists news_radar_articles_saved integer not null default 0,
  add column if not exists news_radar_urgent_leads integer not null default 0,
  add column if not exists news_radar_schedule_overrides integer not null default 0,
  add column if not exists news_radar_source_failures integer not null default 0,
  add column if not exists news_radar_errors integer not null default 0;

alter table public.research_briefs
  add column if not exists editorial_draft text,
  add column if not exists rewrite_source_ids jsonb not null default '[]'::jsonb,
  add column if not exists rewrite_status varchar(40) not null default 'not_generated';

insert into public.sources (
  id, name, url, source_type, category, authority_level, description,
  active, feed_url, crawl_interval_minutes, last_status
) values
  (
    gen_random_uuid()::text, 'BBC News Africa', 'https://www.bbc.com/news/world/africa',
    'news_publisher', 'general', 'secondary',
    'International public-service news publisher. Africa desk; use as a secondary report, not a substitute for Nigerian primary sources.',
    true, 'https://feeds.bbci.co.uk/news/world/africa/rss.xml', 10, 'not_checked'
  ),
  (
    gen_random_uuid()::text, 'CNN Africa', 'https://edition.cnn.com/africa',
    'news_publisher', 'general', 'secondary',
    'International news publisher. Africa coverage; individual stories must be independently corroborated.',
    true, null, 10, 'not_checked'
  ),
  (
    gen_random_uuid()::text, 'Nigerian Television Authority', 'https://nta.ng/',
    'news_publisher', 'general', 'secondary',
    'Nigerian public television publisher. Official statements must still be checked against primary records where possible.',
    true, null, 10, 'not_checked'
  )
on conflict (url) do update set
  name = excluded.name,
  source_type = excluded.source_type,
  category = excluded.category,
  authority_level = excluded.authority_level,
  description = excluded.description,
  active = true,
  feed_url = coalesce(excluded.feed_url, public.sources.feed_url),
  crawl_interval_minutes = 10;

-- Keep the live publishers moving faster than reference and specialist sites.
update public.sources
set crawl_interval_minutes = 10
where active is true and source_type = 'news_publisher';

update public.sources
set crawl_interval_minutes = 20
where active is true and source_type = 'specialist_publication';

update public.sources
set crawl_interval_minutes = 30
where active is true and authority_level in ('primary', 'regulator')
  and source_type not in ('news_publisher', 'specialist_publication');

-- A known 403 source and robots-blocked reference sources should not dominate
-- the live crawl rotation. They remain in the registry for slower rechecks.
update public.sources
set crawl_interval_minutes = 180
where lower(name) = 'thecable';

update public.sources
set crawl_interval_minutes = 720
where lower(name) in ('neiti', 'cbn statistics database');

create or replace function private.api_public_news_impl(
    p_limit integer default 24,
    p_category text default null,
    p_search text default null
)
returns jsonb
language sql
stable
security definer
set search_path = pg_catalog, public, private, pg_temp
as $$
    with candidates as (
        select
            s.id as story_id,
            s.headline,
            s.category,
            s.verification_status,
            s.updated_at as story_updated_at,
            a.id as article_id,
            a.title as article_title,
            coalesce(nullif(a.publisher, ''), src.name) as publisher,
            coalesce(a.original_url, a.canonical_url) as source_url,
            a.published_at,
            a.retrieved_at,
            left(regexp_replace(coalesce(a.text, ''), '\s+', ' ', 'g'), 520) as excerpt,
            media.image_url,
            case
              when concat_ws(' ', s.headline, a.title, left(coalesce(a.text,''), 3000))
                ~* '(^|[^[:alnum:]])(kidnap(ped|ping|pers)?|abduct(ed|ion|ors)?)([^[:alnum:]]|$)' then 100
              when concat_ws(' ', s.headline, a.title, left(coalesce(a.text,''), 3000))
                ~* '(^|[^[:alnum:]])(boko[[:space:]]+haram|iswap|terror(ism|ist)?|insurgenc(y|ies)|suicide[[:space:]]+bomb(ing|er)?)([^[:alnum:]]|$)' then 98
              when concat_ws(' ', s.headline, a.title, left(coalesce(a.text,''), 3000))
                ~* '(^|[^[:alnum:]])(bomb(ing|ed)?|explosion|gunmen|armed[[:space:]]+attack|mass[[:space:]]+shooting|bandit(s|ry)?|hostage(s)?|ransom)([^[:alnum:]]|$)' then 96
              when concat_ws(' ', s.headline, a.title, left(coalesce(a.text,''), 3000))
                ~* '(^|[^[:alnum:]])(building[[:space:]]+collapse|plane[[:space:]]+crash|train[[:space:]]+crash|multiple[[:space:]]+fatalit(y|ies)|mass[[:space:]]+casualt(y|ies)|stampede|bridge[[:space:]]+collapse)([^[:alnum:]]|$)' then 92
              when concat_ws(' ', s.headline, a.title, left(coalesce(a.text,''), 3000))
                ~* '(^|[^[:alnum:]])(national[[:space:]]+emergency|state[[:space:]]+of[[:space:]]+emergency|evacuation|major[[:space:]]+flood|cholera[[:space:]]+outbreak|epidemic|pandemic|disease[[:space:]]+outbreak)([^[:alnum:]]|$)' then 88
              when concat_ws(' ', s.headline, a.title, left(coalesce(a.text,''), 3000))
                ~* '(^|[^[:alnum:]])(violent[[:space:]]+unrest|riots?|communal[[:space:]]+clashes?|ethnic[[:space:]]+clashes?|insurrection|curfew|civil[[:space:]]+unrest)([^[:alnum:]]|$)' then 78
              when concat_ws(' ', s.headline, a.title, left(coalesce(a.text,''), 3000))
                ~* '(^|[^[:alnum:]])(security[[:space:]]+alert|police[[:space:]]+operation|military[[:space:]]+operation|missing[[:space:]]+children|school[[:space:]]+attack|school[[:space:]]+abduction)([^[:alnum:]]|$)' then 72
              when lower(s.category) in ('security','crime','emergency','public safety','disaster') then 70
              else 0
            end as priority_score,
            row_number() over (
              partition by s.id
              order by a.published_at desc nulls last, a.retrieved_at desc
            ) as position
        from public.stories s
        join public.evidence e on e.story_id = s.id
        join public.articles a on a.id = e.article_id
        join public.sources src on src.id = a.source_id
        left join lateral (
          select va.source_url as image_url
          from public.visual_assets va
          where va.story_id = s.id
            and va.media_type = 'image'
            and va.reuse_approved is true
            and va.illustrative_only is false
            and va.licence_status in ('public_domain','cc_by','cc_by_sa','licensed','permission_granted')
            and va.source_url ~* '^https://'
          order by va.uploaded_at desc nulls last, va.created_at desc
          limit 1
        ) media on true
        where s.verification_status in ('corroborated', 'confirmed_by_primary_evidence')
          and s.editorial_status = 'approved'
          and s.requires_editorial_review is false
          and e.evidence_role in ('supporting', 'primary')
          and coalesce(a.feed_summary, false) is false
          and length(regexp_replace(coalesce(a.text, ''), '\s+', ' ', 'g')) >= 300
          and a.published_at >= now() - interval '24 hours'
          and a.published_at <= now() + interval '5 minutes'
          and a.retrieved_at >= now() - interval '24 hours'
          and a.retrieved_at <= now() + interval '5 minutes'
          and coalesce(a.original_url, a.canonical_url) is not null
          and (nullif(trim(p_category), '') is null or lower(s.category) = lower(trim(p_category)))
          and (
            nullif(trim(p_search), '') is null
            or s.headline ilike '%' || trim(p_search) || '%'
            or a.title ilike '%' || trim(p_search) || '%'
          )
    ),
    eligible as (
      select *,
        case when priority_score >= 90 then 'critical'
             when priority_score >= 70 then 'high'
             else 'standard' end as priority_tier,
        case when priority_score >= 90 then 'Urgent public-safety or national-security coverage'
             when priority_score >= 70 then 'High-priority public-interest coverage'
             else 'Standard editorial priority' end as priority_reason
      from candidates
      where position = 1
    )
    select coalesce(
      jsonb_agg(
        jsonb_build_object(
          'story_id', story_id,
          'headline', headline,
          'category', category,
          'verification_status', verification_status,
          'updated_at', story_updated_at,
          'article_id', article_id,
          'article_title', article_title,
          'publisher', publisher,
          'source_url', source_url,
          'published_at', published_at,
          'retrieved_at', retrieved_at,
          'excerpt', excerpt,
          'image_url', image_url,
          'priority_score', priority_score,
          'priority_tier', priority_tier,
          'priority_reason', priority_reason
        )
        order by priority_score desc, coalesce(published_at, retrieved_at, story_updated_at) desc
      ),
      '[]'::jsonb
    )
    from (
      select *
      from eligible
      order by priority_score desc, coalesce(published_at, retrieved_at, story_updated_at) desc
      limit greatest(1, least(coalesce(p_limit, 24), 60))
    ) ranked_rows;
$$;

-- Preserve the public SECURITY INVOKER wrapper and its existing EXECUTE grants.
