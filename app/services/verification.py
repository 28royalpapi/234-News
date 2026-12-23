from __future__ import annotations

from urllib.parse import urlsplit


def _publisher_host(value: str | None) -> str | None:
    try:
        host = (urlsplit(value or "").hostname or "").lower().removeprefix("www.")
        return host or None
    except ValueError:
        return None


def independent_article_groups(evidence_rows, articles_by_id: dict) -> set[str]:
    """Count reporting groups, never individual articles from the same publisher.

    Syndicated copies share their syndication-group key. Otherwise the original
    publisher host is the independence boundary; content hashes are article
    identities and must not make two articles from one outlet look independent.
    """
    groups: set[str] = set()
    for evidence in evidence_rows:
        if getattr(evidence, "evidence_role", "supporting") not in {"supporting", "primary"} or not getattr(evidence, "article_id", None):
            continue
        article = articles_by_id.get(evidence.article_id)
        if article is None or article.feed_summary:
            continue
        syndication_group = (article.syndication_group or "").strip()
        if syndication_group:
            groups.add("syndication:" + syndication_group)
            continue
        host = _publisher_host(getattr(evidence, "source_url", None))
        if host:
            groups.add("publisher:" + host)
            continue
        publisher = (getattr(article, "publisher", None) or "").strip().lower()
        if publisher:
            groups.add("publisher-name:" + publisher)
    return groups


def has_primary_source_evidence(
    evidence_rows, articles_by_id: dict, sources_by_id: dict
) -> bool:
    """A primary confirmation requires a full article from a registered primary source."""
    for evidence in evidence_rows:
        if evidence.evidence_role != "primary" or not evidence.article_id:
            continue
        article = articles_by_id.get(evidence.article_id)
        if article is None or article.feed_summary:
            continue
        source = sources_by_id.get(article.source_id)
        if source is not None and (
            source.authority_level in {"primary", "regulator"}
            or getattr(source, "source_type", None) in {"primary_institution", "regulator"}
        ):
            return True
    return False


def approval_allowed(verification_status: str, evidence_rows, articles_by_id: dict, sources_by_id: dict) -> bool:
    """Require source-backed verification before a story can receive editorial approval."""
    if verification_status == "corroborated":
        return len(independent_article_groups(evidence_rows, articles_by_id)) >= 2
    if verification_status == "confirmed_by_primary_evidence":
        return has_primary_source_evidence(evidence_rows, articles_by_id, sources_by_id)
    return False


def canonical_publisher_host(article) -> str | None:
    """Resolve the original publisher host for a retrieved article."""
    for value in (
        getattr(article, "original_url", None),
        getattr(article, "canonical_url", None),
    ):
        host = _publisher_host(value)
        if host:
            return host
    return None


def shares_reporting_group(left_article, right_article) -> bool:
    """Treat a publisher domain or syndication family as one reporting group."""
    left_syndication = (getattr(left_article, "syndication_group", None) or "").strip()
    right_syndication = (getattr(right_article, "syndication_group", None) or "").strip()
    if left_syndication and right_syndication and left_syndication == right_syndication:
        return True
    left_host = canonical_publisher_host(left_article)
    right_host = canonical_publisher_host(right_article)
    return bool(left_host and right_host and left_host == right_host)
