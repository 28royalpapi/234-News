from __future__ import annotations

from urllib.parse import urlsplit


def _publisher_host(value: str | None) -> str | None:
    try:
        host = (urlsplit(value or "").hostname or "").lower().removeprefix("www.")
        return host or None
    except ValueError:
        return None


def independent_article_groups(evidence_rows, articles_by_id: dict) -> set[str]:
    """Count connected reporting groups across publisher domains and syndication IDs.

    Two items are the same reporting group if they come from the same publisher
    domain OR share the same syndication identifier. This is transitive: when
    two publishers carry one wire report, and one of those publishers adds a
    second differently labelled wire item, all of those records remain one
    source group. Content hashes are article identities, not independence keys.
    """
    records: list[tuple[str | None, str | None, str | None]] = []
    for evidence in evidence_rows:
        if (
            getattr(evidence, "evidence_role", "supporting") not in {"supporting", "primary"}
            or not getattr(evidence, "article_id", None)
        ):
            continue
        article = articles_by_id.get(evidence.article_id)
        if article is None or getattr(article, "feed_summary", False):
            continue

        host = canonical_publisher_host(article) or _publisher_host(
            getattr(evidence, "source_url", None)
        )
        syndication = (getattr(article, "syndication_group", None) or "").strip() or None
        publisher = (getattr(article, "publisher", None) or "").strip().casefold() or None
        if not host and not syndication and not publisher:
            continue
        records.append((host, syndication, publisher))

    parent = list(range(len(records)))

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(left: int, right: int) -> None:
        root_left, root_right = find(left), find(right)
        if root_left != root_right:
            parent[root_right] = root_left

    seen_hosts: dict[str, int] = {}
    seen_syndications: dict[str, int] = {}
    seen_publishers: dict[str, int] = {}
    for index, (host, syndication, publisher) in enumerate(records):
        if host:
            if host in seen_hosts:
                union(index, seen_hosts[host])
            else:
                seen_hosts[host] = index
        if syndication:
            if syndication in seen_syndications:
                union(index, seen_syndications[syndication])
            else:
                seen_syndications[syndication] = index
        if not host and not syndication and publisher:
            if publisher in seen_publishers:
                union(index, seen_publishers[publisher])
            else:
                seen_publishers[publisher] = index

    components: dict[int, list[tuple[str | None, str | None, str | None]]] = {}
    for index, record in enumerate(records):
        components.setdefault(find(index), []).append(record)

    groups: set[str] = set()
    for component in components.values():
        syndications = sorted({record[1] for record in component if record[1]})
        hosts = sorted({record[0] for record in component if record[0]})
        publishers = sorted({record[2] for record in component if record[2]})
        if syndications:
            groups.add("syndication:" + syndications[0])
        elif hosts:
            groups.add("publisher:" + hosts[0])
        elif publishers:
            groups.add("publisher-name:" + publishers[0])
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
