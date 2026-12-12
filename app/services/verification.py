from __future__ import annotations


def independent_article_groups(evidence_rows, articles_by_id: dict) -> set[str]:
    """Count independent publisher/syndication components, not article rows.

    Articles from the same registered source are one source group even when they
    have different headline signatures. Articles from different sources that
    share a syndication/content group are also one group. The union-find below
    handles both relationships transitively.
    """
    parents: dict[str, str] = {}
    component_labels: dict[str, str] = {}
    candidate_group_keys: list[str] = []

    def find(key: str) -> str:
        parent = parents.setdefault(key, key)
        if parent != key:
            parents[key] = find(parent)
        return parents[key]

    def union(left: str, right: str) -> None:
        root_left = find(left)
        root_right = find(right)
        if root_left != root_right:
            # Stable representative choice keeps results deterministic.
            if root_left <= root_right:
                parents[root_right] = root_left
            else:
                parents[root_left] = root_right

    for evidence in evidence_rows:
        # Candidate links, context and contradictions do not count until accepted.
        if getattr(evidence, "evidence_role", "supporting") not in {"supporting", "primary"}:
            continue
        if not evidence.article_id:
            continue
        article = articles_by_id.get(evidence.article_id)
        if article is None or article.feed_summary:
            continue

        syndication_group = getattr(article, "syndication_group", None) or getattr(
            article, "content_hash", None
        )
        source_id = getattr(article, "source_id", None)
        publisher = " ".join(str(getattr(article, "publisher", "") or "").lower().split())
        source_identity = str(source_id) if source_id else publisher
        keys: list[str] = []
        if source_identity:
            keys.append("source:" + source_identity)
        if syndication_group:
            keys.append("syndication:" + str(syndication_group))
            candidate_group_keys.append(keys[-1])
        if not keys:
            continue
        for key in keys:
            find(key)
        for key in keys[1:]:
            union(keys[0], key)

        label = str(syndication_group or source_identity)
        root = find(keys[0])
        if root not in component_labels:
            component_labels[root] = label

    # Resolve labels after all unions, because later records may join components.
    final_labels: dict[str, str] = {}
    for key in candidate_group_keys:
        root = find(key)
        if root not in final_labels:
            final_labels[root] = component_labels.get(root, key.removeprefix("syndication:"))
    return set(final_labels.values())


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
