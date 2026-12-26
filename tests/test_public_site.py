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
    def __init__(self, article_rows=None):
        self.statements = []
        self.article_rows = article_rows or []

    def execute(self, statement, params=None):
        sql = str(statement)
        self.statements.append(sql)
        if "select id,headline,verification_status,updated_at" in sql:
            return _FakeRows(first={
                "id": "story-id",
                "headline": "A verified Nigerian news story",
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
