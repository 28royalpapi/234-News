-- Keep elevated data reads in a non-exposed schema. The public functions
-- become SECURITY INVOKER façades with explicitly limited EXECUTE grants.
create schema if not exists private;

revoke all on schema private from public;
grant usage on schema private to anon, authenticated;

alter function public.api_public_news(integer, text, text) set schema private;
alter function private.api_public_news(integer, text, text) rename to api_public_news_impl;
alter function public.api_public_news_detail(text) set schema private;
alter function private.api_public_news_detail(text) rename to api_public_news_detail_impl;
alter function public.api_public_schedule() set schema private;
alter function private.api_public_schedule() rename to api_public_schedule_impl;
alter function public.api_public_broadcast_live() set schema private;
alter function private.api_public_broadcast_live() rename to api_public_broadcast_live_impl;
alter function public.api_public_broadcast_releases(integer) set schema private;
alter function private.api_public_broadcast_releases(integer) rename to api_public_broadcast_releases_impl;

revoke all on function private.api_public_news_impl(integer, text, text) from public, anon, authenticated;
revoke all on function private.api_public_news_detail_impl(text) from public, anon, authenticated;
revoke all on function private.api_public_schedule_impl() from public, anon, authenticated;
revoke all on function private.api_public_broadcast_live_impl() from public, anon, authenticated;
revoke all on function private.api_public_broadcast_releases_impl(integer) from public, anon, authenticated;

grant execute on function private.api_public_news_impl(integer, text, text) to anon, authenticated;
grant execute on function private.api_public_news_detail_impl(text) to anon, authenticated;
grant execute on function private.api_public_schedule_impl() to anon, authenticated;
grant execute on function private.api_public_broadcast_live_impl() to anon, authenticated;
grant execute on function private.api_public_broadcast_releases_impl(integer) to anon, authenticated;

create or replace function public.api_public_news(
    p_limit integer default 24,
    p_category text default null,
    p_search text default null
)
returns jsonb language sql stable security invoker
set search_path = pg_catalog, public, pg_temp
as $$ select private.api_public_news_impl(
    greatest(1, least(coalesce(p_limit, 24), 60)),
    case when length(coalesce(trim(p_category), '')) <= 60 then p_category else null end,
    case when length(coalesce(trim(p_search), '')) <= 100 then p_search else null end
); $$;

create or replace function public.api_public_news_detail(p_story_id text)
returns jsonb language sql stable security invoker
set search_path = pg_catalog, public, pg_temp
as $$ select private.api_public_news_detail_impl(left(coalesce(p_story_id, ''), 200)); $$;

create or replace function public.api_public_schedule()
returns jsonb language sql stable security invoker
set search_path = pg_catalog, public, pg_temp
as $$ select private.api_public_schedule_impl(); $$;

create or replace function public.api_public_broadcast_live()
returns jsonb language sql stable security invoker
set search_path = pg_catalog, public, pg_temp
as $$ select private.api_public_broadcast_live_impl(); $$;

create or replace function public.api_public_broadcast_releases(p_limit integer default 20)
returns jsonb language sql stable security invoker
set search_path = pg_catalog, public, pg_temp
as $$ select private.api_public_broadcast_releases_impl(
    greatest(1, least(coalesce(p_limit, 20), 100))
); $$;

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

comment on function public.api_public_news(integer, text, text)
is 'Intentionally public, sanitized newsroom feed restricted to corroborated, editor-approved and recent source evidence.';
comment on function public.api_public_news_detail(text)
is 'Intentionally public, sanitized story detail restricted to corroborated, editor-approved and recent source evidence.';
comment on function public.api_public_schedule()
is 'Intentionally public, sanitized seven-day programme schedule.';
comment on function public.api_public_broadcast_live()
is 'Intentionally public live status; excludes private stream keys and internal identifiers.';
comment on function public.api_public_broadcast_releases(integer)
is 'Intentionally public releases that have actually published to the website.';
