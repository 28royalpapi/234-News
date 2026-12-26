from app import public_site_api


class _FakeRows:
    def mappings(self):
        return self

    def all(self):
        return []


class _FakeSession:
    def __init__(self):
        self.statements = []

    def execute(self, statement, params=None):
        self.statements.append(str(statement))
        return _FakeRows()

    def close(self):
        pass


def test_public_news_requires_recent_publication_not_recent_retrieval(monkeypatch):
    fake = _FakeSession()
    monkeypatch.setattr(public_site_api, "SessionLocal", lambda: fake)

    assert public_site_api.public_news(limit=10) == []
    sql = "
".join(fake.statements)

    assert "a.published_at >= now() - interval '72 hours'" in sql
    assert "a.published_at <= now() + interval '5 minutes'" in sql
    assert "a.retrieved_at >= now() - interval" not in sql
    assert "s.editorial_status='approved'" in sql
    assert "s.verification_status in ('corroborated','confirmed_by_primary_evidence')" in sql
    assert "coalesce(a.feed_summary,false) is false" in sql


def test_public_story_detail_applies_the_same_recent_publication_filter(monkeypatch):
    fake = _FakeSession()
    monkeypatch.setattr(public_site_api, "SessionLocal", lambda: fake)

    public_site_api.public_news_detail("story-id")
    sql = "
".join(fake.statements)

    assert "a.published_at >= now() - interval '72 hours'" in sql
    assert "a.published_at <= now() + interval '5 minutes'" in sql
