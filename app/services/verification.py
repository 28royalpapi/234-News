from __future__ import annotations

import re
import unicodedata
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
    """Build aliases for registered sources, identical text, syndication and publishers."""
    keys: list[str] = []
    source_id = getattr(article, "source_id", None)
    if source_id:
        keys.append("source:" + str(source_id))

    # Publisher labels catch duplicate registry entries whose URLs or
    # syndication fingerprints differ but which identify the same outlet.
    publisher = getattr(article, "publisher", None)
    if publisher:
        publisher_name = unicodedata.normalize("NFKC", str(publisher)).casefold()
        publisher_name = re.sub(r"[^\w]+", " ", publisher_name, flags=re.UNICODE).strip()
        if publisher_name and publisher_name not in {"unknown", "unknown publisher", "n a", "na"}:
            keys.append("publisher-name:" + publisher_name)

    # Keep both values: syndication_group often fingerprints a URL, while
    # content_hash fingerprints the actual article text. Either can expose a
    # copied report even when the other value differs.
    syndication_group = getattr(article, "syndication_group", None)
    if syndication_group:
        keys.append("syndication:" + str(syndication_group))
    content_hash = getattr(article, "content_hash", None)
    if content_hash:
        keys.append("content-hash:" + str(content_hash))

    # A syndication record can preserve the original publisher URL even when
    # the visible article is hosted by a different outlet.
    for url in (
        getattr(article, "original_publisher_url", None),
        getattr(article, "original_url", None),
        getattr(article, "canonical_url", None),
    ):
        host = canonical_publisher_host(url)
        if host:
            key = "publisher-host:" + host
            if key not in keys:
                keys.append(key)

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


def has_contradictory_evidence(evidence_rows) -> bool:
    """A story remains disputed while any contradictory evidence is unresolved."""
    return any(
        getattr(row, "evidence_role", None) == "contradictory"
        for row in evidence_rows
    )




def derive_story_verification_status(evidence_rows, articles_by_id: dict, sources_by_id: dict) -> str:
    """Recompute story status after an editor resolves contradictory evidence."""
    if has_contradictory_evidence(evidence_rows):
        return "disputed"
    if has_primary_source_evidence(evidence_rows, articles_by_id, sources_by_id):
        return "confirmed_by_primary_evidence"
    groups = independent_article_groups(evidence_rows, articles_by_id)
    if len(groups) >= 2:
        return "corroborated"
    if len(groups) == 1:
        return "developing"
    return "unverified"

def approval_allowed(verification_status: str, evidence_rows, articles_by_id: dict, sources_by_id: dict) -> bool:
    """Require source-backed verification and no unresolved contradiction before approval."""
    if has_contradictory_evidence(evidence_rows):
        return False
    if verification_status == "corroborated":
        return len(independent_article_groups(evidence_rows, articles_by_id)) >= 2
    if verification_status == "confirmed_by_primary_evidence":
        return has_primary_source_evidence(evidence_rows, articles_by_id, sources_by_id)
    return False



def require_editorial_independence_confirmation(
    decision: str, evidence_role: str, confirmed: bool
) -> None:
    """Require an explicit editor check before a report can support verification."""
    if decision == "accept" and evidence_role in {"supporting", "primary"} and not confirmed:
        raise ValueError(
            "Confirm that you checked the original article and it is not copied or syndicated from another report."
        )
