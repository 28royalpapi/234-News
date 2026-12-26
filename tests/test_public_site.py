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
    def __init__(self):
        self.statements = []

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
        return _FakeRows(rows=[])

    def close(self):
        pass


def test_public_news_requires_recent_publication_not_recent_retrieval(monkeypatch):
    fake = _FakeSession()
    monkeypatch.setattr(public_site_api, "SessionLocal", lambda: fake)

    assert public_site_api.public_news(limit=10) == []
    sql = "\n".join(fake.statements)

    assert "a.published_at >= now() - interval '72 hours'" in sql
    assert "a.published_at <= now() + interval '5 minutes'" in sql
    assert "a.retrieved_at >= now() - interval" not in sql
    assert "s.editorial_status='approved'" in sql
    assert "s.verification_status in ('corroborated','confirmed_by_primary_evidence')" in sql
    assert "coalesce(a.feed_summary,false) is false" in sql


def test_public_story_detail_applies_the_same_recent_publication_filter(monkeypatch):
    fake = _FakeSession()
    monkeypatch.setattr(public_site_api, "SessionLocal", lambda: fake)

    result = public_site_api.public_news_detail("story-id")
    assert result["story_id"] == "story-id"
    sql = "\n".join(fake.statements)

    assert "a.published_at >= now() - interval '72 hours'" in sql
    assert "a.published_at <= now() + interval '5 minutes'" in sql
    assert "a.retrieved_at >= now() - interval" not in sql
