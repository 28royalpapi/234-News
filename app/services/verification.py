from __future__ import annotations

from urllib.parse import urlsplit


def canonical_publisher_host(url: str | None) -> str | None:
    """Return a normalised publisher hostname for source-independence checks."""
    if not url:
        return None
    try:
        parsed = urlsplit(str(url).strip())
        if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
            return None
        host = parsed.hostname.lower().rstrip(".")
        if host.startswith("www."):
            host = host[4:]
        return host or None
    except ValueError:
        return None


def _reporting_keys(article, article_id: str | None = None) -> list[str]:
    """Build aliases that identify reports from the same publisher/syndication family."""
    keys: list[str] = []
    source_id = getattr(article, "source_id", None)
    if source_id:
        keys.append("source:" + str(source_id))
    syndication = (
        getattr(article, "syndication_group", None)
        or getattr(article, "content_hash", None)
    )
    if syndication:
        keys.append(str(syndication))
    host = canonical_publisher_host(
        getattr(article, "original_url", None)
        or getattr(article, "canonical_url", None)
    )
    if host:
        keys.append("publisher-host:" + host)
    if not keys:
        keys.append("article:" + str(article_id or getattr(article, "id", "unknown")))
    return keys


def shares_reporting_group(first_article, second_article) -> bool:
    """True when reports share a publisher host or syndication/content fingerprint."""
    if getattr(first_article, "feed_summary", False) or getattr(second_article, "feed_summary", False):
        return False
    return bool(set(_reporting_keys(first_article)) & set(_reporting_keys(second_article)))


def independent_article_groups(evidence_rows, articles_by_id: dict) -> set[str]:
    """Return distinct full-text reporting groups, merging same-host and syndicated aliases."""
    parent: dict[str, str] = {}

    def find(key: str) -> str:
        parent.setdefault(key, key)
        if parent[key] != key:
            parent[key] = find(parent[key])
        return parent[key]

    def union(first: str, second: str) -> None:
        root_first, root_second = find(first), find(second)
        if root_first != root_second:
            parent[root_second] = root_first

    article_groups: list[list[str]] = []
    for evidence in evidence_rows:
        # Candidate links, context and contradictions cannot count as corroboration.
        if getattr(evidence, "evidence_role", "supporting") not in {"supporting", "primary"}:
            continue
        if not evidence.article_id:
            continue
        article = articles_by_id.get(evidence.article_id)
        if article is None or getattr(article, "feed_summary", False):
            continue
        keys = _reporting_keys(article, evidence.article_id)
        for key in keys:
            find(key)
        for key in keys[1:]:
            union(keys[0], key)
        article_groups.append(keys)

    return {find(keys[0]) for keys in article_groups}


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
