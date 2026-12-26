from __future__ import annotations

from contextlib import contextmanager

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import text

from app.db import SessionLocal
from app.config import PUBLIC_DATA_PROVIDER
from app.services.public_data import call_public_rpc, PublicDataError

router = APIRouter(prefix="/api/public", tags=["public newsroom website"])


def _public_rpc(name: str, payload: dict):
    try:
        return call_public_rpc(name, payload)
    except PublicDataError as exc:
        raise HTTPException(503, "Public newsroom data is temporarily unavailable.") from exc

# The public news surface is intentionally stricter than the internal archive:
# both source publication and newsroom retrieval must be recent.


@contextmanager
def _session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.get("/news")
def public_news(
    limit: int = Query(default=24, ge=1, le=60),
    category: str | None = Query(default=None, max_length=60),
    search: str | None = Query(default=None, max_length=100),
):
    category_text = category.strip() if isinstance(category, str) else ""
    search_text = search.strip() if isinstance(search, str) else ""
    category_value = category_text or None
    search_value = search_text or None
    if PUBLIC_DATA_PROVIDER == "supabase_rpc":
        result = _public_rpc("api_public_news", {
            "p_limit": limit, "p_category": category_value, "p_search": search_value,
        })
        return result if isinstance(result, list) else []
    with _session() as db:
        rows = db.execute(text("""
            with eligible as (
                select s.id as story_id,s.headline,s.category,s.verification_status,
                       s.updated_at as story_updated_at,a.id as article_id,
                       a.title as article_title,
                       coalesce(nullif(a.publisher,''),src.name) as publisher,
                       coalesce(a.original_url,a.canonical_url) as source_url,
                       a.published_at,a.retrieved_at,
                       left(regexp_replace(coalesce(a.text,''), '\\s+', ' ', 'g'), 520) as excerpt,
                       row_number() over (
                         partition by s.id
                         order by a.published_at desc nulls last,a.retrieved_at desc
                       ) as position
                from public.stories s
                join public.evidence e on e.story_id=s.id
                join public.articles a on a.id=e.article_id
                join public.sources src on src.id=a.source_id
                where s.verification_status in ('corroborated','confirmed_by_primary_evidence')
                  and s.editorial_status='approved'
                  and s.requires_editorial_review is false
                  and e.evidence_role in ('supporting','primary')
                  and coalesce(a.feed_summary,false) is false
                  and length(regexp_replace(coalesce(a.text,''), '\\s+', ' ', 'g')) >= 300
                  and a.published_at >= now() - interval '24 hours'
                  and a.published_at <= now() + interval '5 minutes'
                  and a.retrieved_at >= now() - interval '24 hours'
                  and a.retrieved_at <= now() + interval '5 minutes'
                  and coalesce(a.original_url,a.canonical_url) is not null
                  and (:category is null or lower(s.category)=lower(:category))
                  and (:search is null or s.headline ilike '%' || :search || '%'
                       or a.title ilike '%' || :search || '%')
            )
            select story_id,headline,category,verification_status,story_updated_at,article_id,
                   article_title,publisher,source_url,published_at,retrieved_at,excerpt
            from eligible where position=1
            order by coalesce(published_at,retrieved_at,story_updated_at) desc
            limit :limit
        """), {"limit": limit, "category": category_value, "search": search_value}).mappings().all()
        return [{
            "story_id":r["story_id"],"headline":r["headline"],"category":r["category"],
            "verification_status":r["verification_status"],
            "updated_at":r["story_updated_at"].isoformat() if r["story_updated_at"] else None,
            "article_id":r["article_id"],"article_title":r["article_title"],
            "publisher":r["publisher"],"source_url":r["source_url"],
            "published_at":r["published_at"].isoformat() if r["published_at"] else None,
            "retrieved_at":r["retrieved_at"].isoformat() if r["retrieved_at"] else None,
            "excerpt":r["excerpt"],
        } for r in rows]


@router.get("/schedule")
def public_schedule():
    """Return the active Monday-to-Sunday programme grid in Africa/Lagos time."""
    if PUBLIC_DATA_PROVIDER == "supabase_rpc":
        result = _public_rpc("api_public_schedule", {})
        return result if isinstance(result, list) else []
    with _session() as db:
        rows = db.execute(text("""
            select p.name as programme,p.slug,p.description,
                   ps.weekday, to_char(ps.start_time,'HH24:MI') as start_time,
                   ps.duration_minutes, ps.presenter, ps.format_notes
            from public.programme_slots ps
            join public.programmes p on p.id=ps.programme_id
            where ps.active is true and p.active is true
            order by ps.weekday,ps.start_time,p.name
        """)).mappings().all()
        day_names = ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"]
        schedule = {index: {"weekday": index, "day": name, "slots": []}
                    for index, name in enumerate(day_names)}
        for row in rows:
            slot = {
                "programme": row["programme"], "slug": row["slug"],
                "description": row["description"], "start_time": row["start_time"],
                "duration_minutes": row["duration_minutes"],
                "presenter": row["presenter"], "format_notes": row["format_notes"],
            }
            schedule[row["weekday"]]["slots"].append(slot)
        return [schedule[index] for index in range(7)]


@router.get("/news/{story_id}")
def public_news_detail(story_id: str):
    if PUBLIC_DATA_PROVIDER == "supabase_rpc":
        result = _public_rpc("api_public_news_detail", {"p_story_id": story_id})
        if not isinstance(result, dict):
            raise HTTPException(404, "Approved news story with recent source evidence not found.")
        return result
    with _session() as db:
        story=db.execute(text("""
            select id,headline,category,verification_status,updated_at
            from public.stories
            where id=:story_id
              and verification_status in ('corroborated','confirmed_by_primary_evidence')
              and editorial_status='approved'
              and requires_editorial_review is false
        """),{"story_id":story_id}).mappings().first()
        if story is None:
            raise HTTPException(404,"Approved news story not found.")
        rows=db.execute(text("""
            select a.id as article_id,a.title,
                   coalesce(nullif(a.publisher,''),src.name) as publisher,
                   coalesce(a.original_url,a.canonical_url) as source_url,
                   a.published_at,a.retrieved_at,
                   left(regexp_replace(coalesce(a.text,''), '\\s+', ' ', 'g'), 800) as excerpt,
                   e.evidence_role
            from public.evidence e
            join public.articles a on a.id=e.article_id
            join public.sources src on src.id=a.source_id
            where e.story_id=:story_id and e.evidence_role in ('supporting','primary')
              and coalesce(a.feed_summary,false) is false
              and length(regexp_replace(coalesce(a.text,''), '\\s+', ' ', 'g')) >= 300
              and a.published_at >= now() - interval '24 hours'
              and a.published_at <= now() + interval '5 minutes'
              and a.retrieved_at >= now() - interval '24 hours'
              and a.retrieved_at <= now() + interval '5 minutes'
            order by a.published_at desc nulls last,a.retrieved_at desc limit 12
        """),{"story_id":story_id}).mappings().all()
        if not rows:
            raise HTTPException(404,"This story no longer has a source article inside the 24-hour public freshness window.")
        return {
            "story_id":story["id"],"headline":story["headline"],"category":story["category"],
            "verification_status":story["verification_status"],
            "updated_at":story["updated_at"].isoformat() if story["updated_at"] else None,
            "sources":[{
                "article_id":r["article_id"],"title":r["title"],"publisher":r["publisher"],
                "source_url":r["source_url"],
                "published_at":r["published_at"].isoformat() if r["published_at"] else None,
                "retrieved_at":r["retrieved_at"].isoformat() if r["retrieved_at"] else None,
                "excerpt":r["excerpt"],"evidence_role":r["evidence_role"],
            } for r in rows],
        }
