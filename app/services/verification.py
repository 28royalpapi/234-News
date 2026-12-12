from __future__ import annotations


def independent_article_groups(evidence_rows, articles_by_id: dict) -> set[str]:
    """Return distinct syndication/content groups represented by full article evidence."""
    groups: set[str] = set()
    for evidence in evidence_rows:
        # Candidate links, context and contradictions must not count as independent
        # corroboration until an editor explicitly accepts them as supporting evidence.
        if getattr(evidence, "evidence_role", "supporting") not in {"supporting", "primary"}:
            continue
        if not evidence.article_id:
            continue
        article = articles_by_id.get(evidence.article_id)
        if article is None or article.feed_summary:
            continue
        group = article.syndication_group or article.content_hash
        if group:
            groups.add(group)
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
