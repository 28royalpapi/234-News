-- Public, read-only data surface for the Vercel-hosted 234 News website.
-- SECURITY DEFINER functions deliberately return selected public fields only.
-- Internal tables remain protected by their existing RLS policies (no table grants are added).

create or replace function public.api_public_news(
    p_limit integer default 24,
    p_category text default null,
    p_search text default null
)
returns jsonb
language sql
stable
security definer
set search_path = pg_catalog, public, pg_temp
as $$
    with eligible as (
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
            row_number() over (
                partition by s.id
                order by a.published_at desc nulls last, a.retrieved_at desc
            ) as position
        from public.stories s
        join public.evidence e on e.story_id = s.id
        join public.articles a on a.id = e.article_id
        join public.sources src on src.id = a.source_id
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
    )
    select coalesce(jsonb_agg(to_jsonb(public_rows) order by public_rows.sort_at desc), '[]'::jsonb)
    from (
        select
            story_id,
            headline,
            category,
            verification_status,
            story_updated_at as updated_at,
            article_id,
            article_title,
            publisher,
            source_url,
            published_at,
            retrieved_at,
            excerpt,
            coalesce(published_at, retrieved_at, story_updated_at) as sort_at
        from eligible
        where position = 1
        order by coalesce(published_at, retrieved_at, story_updated_at) desc
        limit greatest(1, least(coalesce(p_limit, 24), 60))
    ) public_rows;
$$;

create or replace function public.api_public_news_detail(p_story_id text)
returns jsonb
language sql
stable
security definer
set search_path = pg_catalog, public, pg_temp
as $$
    with approved_story as (
        select s.id, s.headline, s.category, s.verification_status, s.updated_at
        from public.stories s
        where s.id = p_story_id
          and s.verification_status in ('corroborated', 'confirmed_by_primary_evidence')
          and s.editorial_status = 'approved'
          and s.requires_editorial_review is false
    ),
    recent_sources as (
        select
            a.id as article_id,
            a.title,
            coalesce(nullif(a.publisher, ''), src.name) as publisher,
            coalesce(a.original_url, a.canonical_url) as source_url,
            a.published_at,
            a.retrieved_at,
            left(regexp_replace(coalesce(a.text, ''), '\s+', ' ', 'g'), 800) as excerpt,
            e.evidence_role
        from public.evidence e
        join public.articles a on a.id = e.article_id
        join public.sources src on src.id = a.source_id
        where e.story_id = p_story_id
          and e.evidence_role in ('supporting', 'primary')
          and coalesce(a.feed_summary, false) is false
          and length(regexp_replace(coalesce(a.text, ''), '\s+', ' ', 'g')) >= 300
          and a.published_at >= now() - interval '24 hours'
          and a.published_at <= now() + interval '5 minutes'
          and a.retrieved_at >= now() - interval '24 hours'
          and a.retrieved_at <= now() + interval '5 minutes'
          and coalesce(a.original_url, a.canonical_url) is not null
        order by a.published_at desc nulls last, a.retrieved_at desc
        limit 12
    )
    select case
        when not exists (select 1 from approved_story) then null
        when not exists (select 1 from recent_sources) then null
        else (
            select jsonb_build_object(
                'story_id', s.id,
                'headline', s.headline,
                'category', s.category,
                'verification_status', s.verification_status,
                'updated_at', s.updated_at,
                'sources', (
                    select coalesce(jsonb_agg(jsonb_build_object(
                        'article_id', rs.article_id,
                        'title', rs.title,
                        'publisher', rs.publisher,
                        'source_url', rs.source_url,
                        'published_at', rs.published_at,
                        'retrieved_at', rs.retrieved_at,
                        'excerpt', rs.excerpt,
                        'evidence_role', rs.evidence_role
                    ) order by rs.published_at desc nulls last, rs.retrieved_at desc), '[]'::jsonb)
                    from recent_sources rs
                )
            )
            from approved_story s
        )
    end;
$$;

create or replace function public.api_public_schedule()
returns jsonb
language sql
stable
security definer
set search_path = pg_catalog, public, pg_temp
as $$
    with days as (
        select d as weekday,
               (array['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'])[d + 1] as day_name
        from generate_series(0, 6) as d
    ),
    schedule as (
        select
            ps.weekday,
            jsonb_agg(jsonb_build_object(
                'programme', p.name,
                'slug', p.slug,
                'description', p.description,
                'start_time', to_char(ps.start_time, 'HH24:MI'),
                'duration_minutes', ps.duration_minutes,
                'presenter', ps.presenter,
                'format_notes', ps.format_notes
            ) order by ps.start_time, p.name) as slots
        from public.programme_slots ps
        join public.programmes p on p.id = ps.programme_id
        where ps.active is true and p.active is true
        group by ps.weekday
    )
    select coalesce(jsonb_agg(jsonb_build_object(
        'weekday', d.weekday,
        'day', d.day_name,
        'slots', coalesce(s.slots, '[]'::jsonb)
    ) order by d.weekday), '[]'::jsonb)
    from days d
    left join schedule s on s.weekday = d.weekday;
$$;

create or replace function public.api_public_broadcast_live()
returns jsonb
language sql
stable
security definer
set search_path = pg_catalog, public, pg_temp
as $$
    select coalesce(
        (
            select jsonb_build_object(
                'live', l.status in ('live', 'live_web_only'),
                'status', l.status,
                'title', l.title,
                'web_hls_url', l.web_hls_url,
                'youtube_watch_url', case
                    when l.youtube_video_id is not null
                    then 'https://www.youtube.com/watch?v=' || l.youtube_video_id
                    else null
                end,
                'started_at', l.started_at
            )
            from public.live_broadcast_sessions l
            where l.status in ('live', 'live_web_only', 'starting')
            order by l.started_at desc nulls last, l.created_at desc
            limit 1
        ),
        jsonb_build_object(
            'live', false,
            'status', 'offline',
            'title', '234 News Live',
            'web_hls_url', null,
            'youtube_watch_url', null
        )
    );
$$;

create or replace function public.api_public_broadcast_releases(p_limit integer default 20)
returns jsonb
language sql
stable
security definer
set search_path = pg_catalog, public, pg_temp
as $$
    select coalesce(jsonb_agg(to_jsonb(public_releases) order by public_releases.published_at desc nulls last), '[]'::jsonb)
    from (
        select
            r.id,
            r.title,
            r.description,
            r.published_at,
            (
                select coalesce(jsonb_agg(jsonb_build_object(
                    'destination', bp.destination,
                    'url', bp.public_url
                ) order by bp.destination), '[]'::jsonb)
                from public.broadcast_publications bp
                where bp.release_id = r.id
                  and bp.status = 'published'
                  and bp.public_url is not null
                  and bp.destination in ('website', 'youtube', 'facebook', 'instagram', 'tiktok')
            ) as destinations
        from public.broadcast_releases r
        where r.status in ('published', 'partial')
          and exists (
              select 1
              from public.broadcast_publications website
              where website.release_id = r.id
                and website.destination = 'website'
                and website.status = 'published'
                and website.public_url is not null
          )
        order by r.published_at desc nulls last, r.created_at desc
        limit greatest(1, least(coalesce(p_limit, 20), 100))
    ) public_releases;
$$;

revoke all on function public.api_public_news(integer, text, text) from public;
revoke all on function public.api_public_news_detail(text) from public;
revoke all on function public.api_public_schedule() from public;
revoke all on function public.api_public_broadcast_live() from public;
revoke all on function public.api_public_broadcast_releases(integer) from public;

grant execute on function public.api_public_news(integer, text, text) to anon, authenticated;
grant execute on function public.api_public_news_detail(text) to anon, authenticated;
grant execute on function public.api_public_schedule() to anon, authenticated;
grant execute on function public.api_public_broadcast_live() to anon, authenticated;
grant execute on function public.api_public_broadcast_releases(integer) to anon, authenticated;
