from __future__ import annotations

import hashlib
import re
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

TRACKING_KEYS = {"fbclid", "gclid", "mc_cid", "mc_eid", "ref", "referrer"}
STOPWORDS = {"a", "an", "and", "at", "for", "from", "in", "of", "on", "the", "to", "with"}


def canonicalize_url(url: str) -> str:
    parts = urlsplit(url.strip())
    if parts.scheme.lower() not in {"http", "https"} or not parts.netloc:
        raise ValueError("Only absolute HTTP(S) URLs can be canonicalized")
    host = parts.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
             if not k.lower().startswith("utm_") and k.lower() not in TRACKING_KEYS]
    path = re.sub(r"/{2,}", "/", parts.path or "/")
    if path != "/":
        path = path.rstrip("/")
    return urlunsplit((parts.scheme.lower(), host, path, urlencode(query, doseq=True), ""))


def normalized_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "").lower()
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", text)).strip()


def content_fingerprint(title: str, body: str) -> str:
    normalized = normalized_text(title) + "\n" + normalized_text(body)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def title_signature(title: str) -> str:
    tokens = [token for token in normalized_text(title).split()
              if token not in STOPWORDS and len(token) > 1]
    return hashlib.sha256(" ".join(tokens).encode("utf-8")).hexdigest()


def title_similarity(left: str, right: str) -> float:
    a = {t for t in normalized_text(left).split() if t not in STOPWORDS}
    b = {t for t in normalized_text(right).split() if t not in STOPWORDS}
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def syndication_key(original_url: str | None, content_hash: str, signature: str) -> str:
    if original_url:
        return hashlib.sha256(canonicalize_url(original_url).encode("utf-8")).hexdigest()
    return content_hash or signature



def reporting_fingerprint_keys(article) -> set[str]:
    """Return article-level aliases that identify the same syndicated/full-text report."""
    keys = set()
    syndication_group = getattr(article, "syndication_group", None)
    content_hash = getattr(article, "content_hash", None)
    if syndication_group:
        keys.add("syndication:" + str(syndication_group))
    if content_hash:
        keys.add("content-hash:" + str(content_hash))
    if not keys:
        keys.add("article:" + str(getattr(article, "id", "unknown")))
    return keys


def deduplicate_reporting_items(items, article_getter) -> list:
    """Keep the first-ranked copy while merging both URL and full-text aliases."""
    selected = []
    seen_keys = set()
    for item in items:
        keys = reporting_fingerprint_keys(article_getter(item))
        duplicate = bool(seen_keys.intersection(keys))
        # Keep aliases from skipped copies so transitive copies cannot re-enter
        # through a second URL-derived or content-derived fingerprint.
        seen_keys.update(keys)
        if not duplicate:
            selected.append(item)
    return selected
