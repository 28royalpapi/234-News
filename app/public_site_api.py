from __future__ import annotations

from contextlib import contextmanager

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import text

from app.db import SessionLocal

router = APIRouter(prefix="/api/public", tags=["public newsroom website"])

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



@router.get("/presenters")
def public_presenters():
    """Public-safe presenter directory; never expose private voice or engine assets."""
    with _session() as db:
        rows = db.execute(text("""
            select slug, display_name, role, personality_brief, active
            from public.presenter_profiles
            where active is true
            order by case slug when 'amara' then 1 when 'zara' then 2 when 'tunde' then 3 else 4 end,
                     display_name
        """)).mappings().all()
        return [{
            "slug": row["slug"],
            "display_name": row["display_name"],
            "role": row["role"],
            "description": row["personality_brief"],
            "portrait_url": "/static/media/amara-concept.webp" if row["slug"] == "amara" else None,
            "portrait_status": "original concept awaiting approval" if row["slug"] == "amara" else "portrait pending",
            "synthetic_identity": True,
        } for row in rows]


@router.get("/presenters/{presenter_slug}")
def public_presenter(presenter_slug: str):
    """Public presenter profile plus the programmes assigned to that presenter."""
    with _session() as db:
        row = db.execute(text("""
            select slug, display_name, role, personality_brief
            from public.presenter_profiles
            where slug=:slug and active is true
            limit 1
        """), {"slug": presenter_slug}).mappings().first()
        if not row:
            raise HTTPException(404, "Presenter profile not found")
        slots = db.execute(text("""
            select p.name as programme, p.slug as programme_slug, p.description,
                   ps.weekday, to_char(ps.start_time,'HH24:MI') as start_time,
                   ps.duration_minutes, ps.format_notes
            from public.programme_slots ps
            join public.programmes p on p.id=ps.programme_id
            where ps.active is true and p.active is true
              and lower(coalesce(ps.presenter,''))=lower(:presenter)
            order by ps.weekday, ps.start_time
        """), {"presenter": row["display_name"]}).mappings().all()
        return {
            "slug": row["slug"],
            "display_name": row["display_name"],
            "role": row["role"],
            "description": row["personality_brief"],
            "portrait_url": "/static/media/amara-concept.webp" if row["slug"] == "amara" else None,
            "portrait_status": "original concept awaiting approval" if row["slug"] == "amara" else "portrait pending",
            "synthetic_identity": True,
            "on_air_policy": "Presenters appear individually, one at a time.",
            "programmes": [{
                "name": slot["programme"], "slug": slot["programme_slug"],
                "description": slot["description"], "weekday": slot["weekday"],
                "start_time": slot["start_time"], "duration_minutes": slot["duration_minutes"],
                "format_notes": slot["format_notes"],
            } for slot in slots],
        }


@router.get("/programmes")
def public_programmes():
    """Return public show catalogue with current weekly schedule counts."""
    with _session() as db:
        rows = db.execute(text("""
            select p.slug, p.name, p.description,
                   count(ps.id)::int as weekly_slots,
                   min(ps.start_time) as first_slot
            from public.programmes p
            left join public.programme_slots ps on ps.programme_id=p.id and ps.active is true
            where p.active is true
            group by p.id, p.slug, p.name, p.description
            order by p.name
        """)).mappings().all()
        return [{
            "slug": row["slug"], "name": row["name"],
            "description": row["description"], "weekly_slots": row["weekly_slots"],
        } for row in rows]


@router.get("/programmes/{programme_slug}")
def public_programme(programme_slug: str):
    """Public programme page and its presenter-by-presenter weekly slots."""
    with _session() as db:
        row = db.execute(text("""
            select id, slug, name, description
            from public.programmes
            where slug=:slug and active is true
            limit 1
        """), {"slug": programme_slug}).mappings().first()
        if not row:
            raise HTTPException(404, "Programme not found")
        slots = db.execute(text("""
            select weekday, to_char(start_time,'HH24:MI') as start_time,
                   duration_minutes, presenter, format_notes
            from public.programme_slots
            where programme_id=:programme_id and active is true
            order by weekday, start_time
        """), {"programme_id": row["id"]}).mappings().all()
        return {
            "slug": row["slug"], "name": row["name"], "description": row["description"],
            "slots": [{
                "weekday": slot["weekday"], "start_time": slot["start_time"],
                "duration_minutes": slot["duration_minutes"],
                "presenter": slot["presenter"], "format_notes": slot["format_notes"],
            } for slot in slots],
        }
