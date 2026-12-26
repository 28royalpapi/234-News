from datetime import datetime, timezone

import pytest
from fastapi import HTTPException

from app import public_site_api


class _FakeRows:
    def __init__(self, rows=None, first=None):
        self._rows = rows or []
        self._first = first

    def mappings(self):
        return self

    def all(self):
        return self._rows

    def first(self):
        return self._first


class _FakeSession:
    def __init__(self, article_rows=None, schedule_rows=None):
        self.statements = []
        self.params = []
        self.article_rows = article_rows or []
        self.schedule_rows = schedule_rows or []

    def execute(self, statement, params=None):
        sql = str(statement)
        self.statements.append(sql)
        self.params.append(params or {})
        if "from public.programme_slots" in sql:
            return _FakeRows(rows=self.schedule_rows)
        if "select id,headline,category,verification_status,updated_at" in sql:
            return _FakeRows(first={
                "id": "story-id",
                "headline": "A verified Nigerian news story",
                "category": "Politics",
                "verification_status": "corroborated",
                "updated_at": None,
            })
        if "select a.id as article_id" in sql:
            return _FakeRows(rows=self.article_rows)
        return _FakeRows(rows=[])

    def close(self):
        pass


def _fresh_article():
    now = datetime.now(timezone.utc)
    return {
        "article_id": "article-id",
        "title": "A fresh report",
        "publisher": "Independent publisher",
        "source_url": "https://publisher.example/report",
        "published_at": now,
        "retrieved_at": now,
        "excerpt": "A source-reported excerpt.",
        "evidence_role": "supporting",
    }


def test_public_news_requires_recent_publication_and_recent_retrieval(monkeypatch):
    fake = _FakeSession()
    monkeypatch.setattr(public_site_api, "SessionLocal", lambda: fake)

    assert public_site_api.public_news(limit=10) == []
    sql = "\\n".join(fake.statements)

    assert "a.published_at >= now() - interval '24 hours'" in sql
    assert "a.published_at <= now() + interval '5 minutes'" in sql
    assert "a.retrieved_at >= now() - interval '24 hours'" in sql
    assert "a.retrieved_at <= now() + interval '5 minutes'" in sql
    assert "s.editorial_status='approved'" in sql
    assert "s.verification_status in ('corroborated','confirmed_by_primary_evidence')" in sql
    assert "coalesce(a.feed_summary,false) is false" in sql


def test_public_story_detail_returns_only_when_recent_source_evidence_exists(monkeypatch):
    fake = _FakeSession(article_rows=[_fresh_article()])
    monkeypatch.setattr(public_site_api, "SessionLocal", lambda: fake)

    result = public_site_api.public_news_detail("story-id")
    assert result["story_id"] == "story-id"
    assert len(result["sources"]) == 1
    sql = "\\n".join(fake.statements)

    assert "a.published_at >= now() - interval '24 hours'" in sql
    assert "a.published_at <= now() + interval '5 minutes'" in sql
    assert "a.retrieved_at >= now() - interval '24 hours'" in sql
    assert "a.retrieved_at <= now() + interval '5 minutes'" in sql


def test_public_story_detail_hides_story_when_all_source_evidence_is_stale(monkeypatch):
    fake = _FakeSession(article_rows=[])
    monkeypatch.setattr(public_site_api, "SessionLocal", lambda: fake)

    with pytest.raises(HTTPException) as error:
        public_site_api.public_news_detail("story-id")

    assert error.value.status_code == 404
    assert "24-hour public freshness window" in error.value.detail



def test_public_news_supports_category_and_search_filters(monkeypatch):
    fake = _FakeSession()
    monkeypatch.setattr(public_site_api, "SessionLocal", lambda: fake)

    assert public_site_api.public_news(limit=12, category="Politics", search="budget") == []
    assert fake.params[0] == {
        "limit": 12,
        "category": "Politics",
        "search": "budget",
    }
    sql = fake.statements[0]
    assert "lower(s.category)=lower(:category)" in sql
    assert "s.headline ilike" in sql
    assert "a.published_at >= now() - interval '24 hours'" in sql


def test_public_schedule_returns_all_seven_days_and_keeps_presenters_separate(monkeypatch):
    fake = _FakeSession(schedule_rows=[
        {
            "programme": "Morning Brief",
            "slug": "morning-brief",
            "description": "The morning edition",
            "weekday": 0,
            "start_time": "06:30",
            "duration_minutes": 30,
            "presenter": "amara",
            "format_notes": "Solo presenter",
        },
        {
            "programme": "Sunday Review",
            "slug": "sunday-review",
            "description": "The Sunday edition",
            "weekday": 6,
            "start_time": "21:00",
            "duration_minutes": 60,
            "presenter": "tunde",
            "format_notes": "Solo presenter",
        },
    ])
    monkeypatch.setattr(public_site_api, "SessionLocal", lambda: fake)

    result = public_site_api.public_schedule()
    assert len(result) == 7
    assert result[0]["day"] == "Monday"
    assert result[0]["slots"][0]["presenter"] == "amara"
    assert result[6]["day"] == "Sunday"
    assert result[6]["slots"][0]["presenter"] == "tunde"
    assert all(len(day["slots"]) <= 1 for day in result)
    assert "order by ps.weekday,ps.start_time,p.name" in fake.statements[0].lower()


class _DirectorySession:
    def __init__(self, profile_rows=None, programme_rows=None, slot_rows=None):
        self.profile_rows = profile_rows or []
        self.programme_rows = programme_rows or []
        self.slot_rows = slot_rows or []
        self.statements = []

    def execute(self, statement, params=None):
        sql = str(statement).lower()
        self.statements.append((sql, params or {}))
        if "from public.presenter_profiles" in sql:
            return _FakeRows(rows=self.profile_rows, first=self.profile_rows[0] if self.profile_rows else None)
        if "from public.programmes p" in sql:
            return _FakeRows(rows=self.programme_rows, first=self.programme_rows[0] if self.programme_rows else None)
        if "from public.programme_slots" in sql:
            return _FakeRows(rows=self.slot_rows)
        return _FakeRows()

    def close(self):
        pass


def test_public_presenter_directory_omits_private_voice_and_engine_fields(monkeypatch):
    fake = _DirectorySession(profile_rows=[{
        "slug": "amara",
        "display_name": "Amara",
        "role": "news_presenter",
        "personality_brief": "Calm, clear and curious.",
        "active": True,
    }])
    monkeypatch.setattr(public_site_api, "SessionLocal", lambda: fake)

    result = public_site_api.public_presenters()
    assert result[0]["slug"] == "amara"
    assert result[0]["synthetic_identity"] is True
    assert result[0]["portrait_url"] == "/static/media/amara-concept.webp"
    assert result[0]["portrait_status"] == "original concept awaiting approval"
    assert "voice_status" not in result[0]
    assert "avatar_asset_uri" not in result[0]
    assert "candidate_engine_slug" not in result[0]
    sql = fake.statements[0][0]
    assert "avatar_asset_uri" not in sql
    assert "candidate_engine_slug" not in sql


def test_public_presenter_profile_lists_only_assigned_public_shows(monkeypatch):
    fake = _DirectorySession(
        profile_rows=[{
            "slug": "amara",
            "display_name": "Amara",
            "role": "news_presenter",
            "personality_brief": "Calm, clear and curious.",
        }],
        slot_rows=[{
            "programme": "Morning Brief",
            "programme_slug": "morning-brief",
            "description": "The morning edition.",
            "weekday": 0,
            "start_time": "06:30",
            "duration_minutes": 30,
            "format_notes": "Solo presenter",
        }],
    )
    monkeypatch.setattr(public_site_api, "SessionLocal", lambda: fake)

    result = public_site_api.public_presenter("amara")
    assert result["display_name"] == "Amara"
    assert result["on_air_policy"] == "Presenters appear individually, one at a time."
    assert result["programmes"][0]["slug"] == "morning-brief"
    assert fake.statements[1][1] == {"presenter": "Amara"}


def test_public_presenter_profile_returns_404_for_unknown_slug(monkeypatch):
    fake = _DirectorySession()
    monkeypatch.setattr(public_site_api, "SessionLocal", lambda: fake)
    with pytest.raises(HTTPException) as error:
        public_site_api.public_presenter("unknown-presenter")
    assert error.value.status_code == 404


def test_public_programme_profile_returns_weekly_slots(monkeypatch):
    fake = _DirectorySession(
        programme_rows=[{
            "id": "programme-1",
            "slug": "morning-brief",
            "name": "Morning Brief",
            "description": "The daily morning edition.",
        }],
        slot_rows=[{
            "weekday": 0,
            "start_time": "06:30",
            "duration_minutes": 30,
            "presenter": "Amara",
            "format_notes": "Solo presenter",
        }],
    )
    monkeypatch.setattr(public_site_api, "SessionLocal", lambda: fake)

    result = public_site_api.public_programme("morning-brief")
    assert result["name"] == "Morning Brief"
    assert result["slots"][0]["presenter"] == "Amara"
    assert result["slots"][0]["start_time"] == "06:30"


def test_public_programme_profile_returns_404_for_inactive_or_unknown_show(monkeypatch):
    fake = _DirectorySession()
    monkeypatch.setattr(public_site_api, "SessionLocal", lambda: fake)
    with pytest.raises(HTTPException) as error:
        public_site_api.public_programme("does-not-exist")
    assert error.value.status_code == 404
