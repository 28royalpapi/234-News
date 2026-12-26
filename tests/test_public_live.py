from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.public_api import _fresh_evidence, _live_gate, _status_active


def test_live_status_expires_without_a_fresh_recheck():
    now = datetime.now(timezone.utc)
    active = SimpleNamespace(
        state="ongoing",
        checked_at=now - timedelta(minutes=4),
        expires_at=now + timedelta(minutes=1),
    )
    assert _status_active(active, now)

    expired = SimpleNamespace(
        state="ongoing",
        checked_at=now - timedelta(minutes=6),
        expires_at=now - timedelta(minutes=1),
    )
    assert not _status_active(expired, now)


def test_live_status_requires_a_recheck_within_five_minutes():
    now = datetime.now(timezone.utc)
    stale = SimpleNamespace(
        state="ongoing",
        checked_at=now - timedelta(minutes=5, seconds=1),
        expires_at=now + timedelta(seconds=30),
    )
    assert not _status_active(stale, now)


def test_live_gate_accepts_event_start_supplied_by_the_editor(monkeypatch):
    now = datetime.now(timezone.utc)
    monkeypatch.setattr(
        "app.public_api._fresh_evidence",
        lambda _db, _story, _now: ([{"url": "https://source.example/live"}], True, set()),
    )
    story = SimpleNamespace(
        editorial_status="approved",
        verification_status="confirmed_by_primary_evidence",
        event_at=None,
    )
    allowed, evidence, reason = _live_gate(
        None,
        story,
        now,
        evidence_url="https://source.example/live",
        event_started_at=now - timedelta(minutes=2),
    )
    assert allowed
    assert evidence
    assert not reason


def test_live_gate_rejects_unapproved_story_even_when_fresh_evidence_exists(monkeypatch):
    now = datetime.now(timezone.utc)
    monkeypatch.setattr(
        "app.public_api._fresh_evidence",
        lambda _db, _story, _now: ([{"url": "https://source.example/live"}], True, set()),
    )
    story = SimpleNamespace(
        editorial_status="needs_review",
        verification_status="confirmed_by_primary_evidence",
        event_at=now,
    )
    allowed, evidence, reason = _live_gate(
        None,
        story,
        now,
        evidence_url="https://source.example/live",
    )
    assert not allowed
    assert not evidence
    assert "editor" in reason.lower()



class _EvidenceQuery:
    def __init__(self, rows):
        self.rows = rows

    def join(self, *_args, **_kwargs):
        return self

    def filter(self, *_args, **_kwargs):
        return self

    def all(self):
        return self.rows


class _EvidenceDatabase:
    def __init__(self, rows):
        self.rows = rows

    def query(self, *_args, **_kwargs):
        return _EvidenceQuery(self.rows)


def test_live_evidence_uses_publisher_domains_and_returns_them_safely():
    now = datetime.now(timezone.utc)

    def row(story_id, url, publisher, syndication_group=None):
        article = SimpleNamespace(
            id=story_id,
            published_at=now - timedelta(minutes=4),
            retrieved_at=now - timedelta(minutes=1),
            text=("Current full article reporting with sufficient detail. " * 12),
            feed_summary=False,
            original_url=url,
            canonical_url=url,
            title=publisher + " reports current development",
            publisher=publisher,
            syndication_group=syndication_group,
            content_hash=story_id + "-hash",
            title_signature=story_id + "-title",
        )
        source = SimpleNamespace(
            url=url,
            name=publisher,
            authority_level="secondary",
            source_type="news_publisher",
        )
        evidence = SimpleNamespace(story_id=story_id, article_id=story_id,
                                   evidence_role="supporting")
        return evidence, article, source

    rows = [
        row("one", "https://www.publisher-a.example/one", "Publisher A"),
        row("two", "https://publisher-a.example/two", "Publisher A"),
        row("three", "https://publisher-b.example/three", "Publisher B"),
    ]
    story = SimpleNamespace(id="story-1")
    evidence, has_primary, groups = _fresh_evidence(
        _EvidenceDatabase(rows), story, now
    )
    assert len(evidence) == 3
    assert not has_primary
    assert groups == {"publisher:publisher-a.example", "publisher:publisher-b.example"}
    assert evidence[0]["host"] == "publisher-a.example"


def test_live_evidence_counts_syndicated_copies_as_one_reporting_group():
    now = datetime.now(timezone.utc)
    rows = []
    for article_id, domain in (("one", "publisher-a.example"), ("two", "publisher-b.example")):
        url = "https://" + domain + "/story"
        rows.append((
            SimpleNamespace(story_id="story-1", article_id=article_id,
                            evidence_role="supporting"),
            SimpleNamespace(
                id=article_id,
                published_at=now - timedelta(minutes=3),
                retrieved_at=now - timedelta(minutes=1),
                text=("A sufficiently long report about the same syndicated development. " * 10),
                feed_summary=False,
                original_url=url,
                canonical_url=url,
                title="Same syndicated story",
                publisher=domain,
                syndication_group="wire-shared-article",
                content_hash=article_id,
                title_signature=article_id,
            ),
            SimpleNamespace(url=url, name=domain, authority_level="secondary",
                            source_type="news_publisher"),
        ))
    evidence, has_primary, groups = _fresh_evidence(
        _EvidenceDatabase(rows), SimpleNamespace(id="story-1"), now
    )
    assert len(evidence) == 2
    assert not has_primary
    assert groups == {"syndication:wire-shared-article"}



def test_live_gate_rejects_a_single_secondary_reporting_group(monkeypatch):
    now = datetime.now(timezone.utc)
    monkeypatch.setattr(
        "app.public_api._fresh_evidence",
        lambda _db, _story, _now: ([{"url": "https://one.example/report"}], False,
                                    {"publisher:one.example"}),
    )
    story = SimpleNamespace(
        editorial_status="approved",
        verification_status="corroborated",
        event_at=now - timedelta(minutes=3),
    )
    allowed, evidence, reason = _live_gate(None, story, now)
    assert not allowed
    assert evidence
    assert "two independent" in reason.lower()


def test_live_gate_rejects_event_start_in_the_future(monkeypatch):
    now = datetime.now(timezone.utc)
    story = SimpleNamespace(
        editorial_status="approved",
        verification_status="confirmed_by_primary_evidence",
        event_at=now + timedelta(minutes=10),
    )
    allowed, evidence, reason = _live_gate(None, story, now)
    assert not allowed
    assert not evidence
    assert "future" in reason.lower()


def test_live_evidence_rejects_old_publication_even_when_recently_retrieved():
    now = datetime.now(timezone.utc)
    article = SimpleNamespace(
        published_at=now - timedelta(minutes=61),
        retrieved_at=now - timedelta(minutes=1),
        text=("A full report with enough text to pass the body length rule. " * 8),
        feed_summary=False,
        original_url="https://publisher.example/old-report",
        canonical_url="https://publisher.example/old-report",
        title="Old report",
        publisher="Publisher",
        syndication_group=None,
    )
    source = SimpleNamespace(
        url="https://publisher.example/",
        name="Publisher",
        authority_level="secondary",
        source_type="news_publisher",
    )
    evidence = SimpleNamespace(
        story_id="story-1", article_id="article-1", evidence_role="supporting"
    )
    rows, has_primary, groups = _fresh_evidence(
        _EvidenceDatabase([(evidence, article, source)]),
        SimpleNamespace(id="story-1"),
        now,
    )
    assert rows == []
    assert not has_primary
    assert groups == set()


def test_live_evidence_rejects_feed_summary_as_full_text_evidence():
    now = datetime.now(timezone.utc)
    article = SimpleNamespace(
        published_at=now - timedelta(minutes=2),
        retrieved_at=now - timedelta(minutes=1),
        text=("A sufficiently long feed description, not a full article. " * 8),
        feed_summary=True,
        original_url="https://publisher.example/feed-item",
        canonical_url="https://publisher.example/feed-item",
        title="Feed-only report",
        publisher="Publisher",
        syndication_group=None,
    )
    source = SimpleNamespace(
        url="https://publisher.example/",
        name="Publisher",
        authority_level="secondary",
        source_type="news_publisher",
    )
    evidence = SimpleNamespace(
        story_id="story-1", article_id="article-1", evidence_role="supporting"
    )
    rows, has_primary, groups = _fresh_evidence(
        _EvidenceDatabase([(evidence, article, source)]),
        SimpleNamespace(id="story-1"),
        now,
    )
    assert rows == []
    assert not has_primary
    assert groups == set()



def test_live_gate_rejects_two_articles_from_same_publisher_with_distinct_wire_ids(monkeypatch):
    now = datetime.now(timezone.utc)
    rows = []
    for article_id, wire in (("one", "wire-one"), ("two", "wire-two")):
        url = f"https://same-publisher.example/{article_id}"
        rows.append((
            SimpleNamespace(story_id="story-1", article_id=article_id,
                            evidence_role="supporting", source_url=url),
            SimpleNamespace(
                id=article_id,
                published_at=now - timedelta(minutes=3),
                retrieved_at=now - timedelta(minutes=1),
                text=("Current full-text reporting with enough details for review. " * 12),
                feed_summary=False,
                original_url=url,
                canonical_url=url,
                title="A current developing report",
                publisher="Same Publisher",
                syndication_group=wire,
            ),
            SimpleNamespace(url="https://same-publisher.example/", name="Same Publisher",
                            authority_level="secondary", source_type="news_publisher"),
        ))
    evidence, has_primary, groups = _fresh_evidence(
        _EvidenceDatabase(rows), SimpleNamespace(id="story-1"), now
    )
    assert len(evidence) == 2
    assert not has_primary
    assert len(groups) == 1
