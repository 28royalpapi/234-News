from __future__ import annotations

from app.models import Article
from app.services.dedup import canonicalize_url, normalized_text


def article_evidence_matches(article: Article, source_url: str, excerpt: str) -> bool:
    """Require article-linked evidence to point to the stored URL and quote stored text."""
    try:
        provided_url = canonicalize_url(source_url)
        accepted_urls = {
            article.canonical_url,
            canonicalize_url(article.original_url),
        }
    except (TypeError, ValueError):
        return False

    normalized_excerpt = normalized_text(excerpt)
    normalized_article = normalized_text(article.text)
    return (
        bool(normalized_excerpt)
        and provided_url in accepted_urls
        and normalized_excerpt in normalized_article
    )
