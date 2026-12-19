from __future__ import annotations

import ipaddress
import os
import re
import socket
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx
import trafilatura
from trafilatura.metadata import extract_metadata

from app.services.guest_relations import is_public_https_source, validate_public_professional_email

USER_AGENT = "234NewsGuestResearcher/0.1 (+https://github.com/28royalpapi/234-News)"
BLOCKED_HOSTS = {"localhost", "127.0.0.1", "::1", "searxng", "metadata.google.internal"}
BLOCKED_DOMAINS = {"linkedin.com", "facebook.com", "instagram.com", "x.com", "twitter.com", "tiktok.com"}

def _public_candidate_url(url: str) -> bool:
    if not is_public_https_source(url):
        return False
    parsed = urlsplit(url)
    host = (parsed.hostname or "").casefold().rstrip(".")
    if host in BLOCKED_HOSTS or host.endswith((".localhost", ".local", ".internal")):
        return False
    try:
        ip = ipaddress.ip_address(host)
        if not ip.is_global:
            return False
    except ValueError:
        try:
            resolved = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
            addresses = {item[4][0].split("%", 1)[0] for item in resolved}
            if not addresses or any(not ipaddress.ip_address(address).is_global for address in addresses):
                return False
        except (OSError, ValueError):
            return False
    if any(host == domain or host.endswith("." + domain) for domain in BLOCKED_DOMAINS):
        return False
    return True

async def _robots_allows(client: httpx.AsyncClient, url: str) -> bool:
    parts = urlsplit(url)
    robots_url = f"{parts.scheme}://{parts.netloc}/robots.txt"
    try:
        response = await client.get(robots_url, headers={"User-Agent": USER_AGENT})
        if response.status_code in (404, 410):
            return True
        if not response.is_success:
            return False
        parser = RobotFileParser()
        parser.set_url(robots_url)
        parser.parse(response.text.splitlines())
        return parser.can_fetch(USER_AGENT, url)
    except httpx.HTTPError:
        return False

async def verify_public_professional_email_on_source(email: str, source_url: str) -> bool:
    if not _public_candidate_url(source_url):
        return False
    host = (urlsplit(source_url).hostname or "").casefold()
    timeout = httpx.Timeout(15, connect=5)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
        if not await _robots_allows(client, source_url):
            return False
        try:
            response = await client.get(
                source_url,
                headers={"User-Agent": USER_AGENT, "Accept": "text/html"},
            )
        except httpx.HTTPError:
            return False
        if not response.is_success or "text/html" not in response.headers.get("content-type", "").casefold():
            return False
        if len(response.content) > 2_000_000:
            return False
        final_host = (urlsplit(str(response.url)).hostname or "").casefold()
        if final_host != host:
            return False
        visible = (response.text + " " + (trafilatura.extract(response.text) or "")).casefold()
        return email.strip().casefold() in visible


def _relevance(text: str, query: str) -> tuple[int, list[str]]:
    terms = {t for t in re.findall(r"[\w'-]{3,}", query.casefold()) if t not in {"the", "and", "for", "with", "nigeria"}}
    haystack = (text or "").casefold()
    matched = sorted(term for term in terms if term in haystack)
    return min(100, round(100 * len(matched) / max(1, len(terms)))), matched

async def discover_professional_candidates(topic: str, expertise: str, limit: int = 8) -> dict:
    base = os.getenv("SEARXNG_BASE_URL", "").strip().rstrip("/")
    if not base:
        raise RuntimeError("SearXNG is not configured. Set SEARXNG_BASE_URL on the newsroom host.")
    if not base.startswith("http://") and not base.startswith("https://"):
        raise RuntimeError("SEARXNG_BASE_URL must be an HTTP(S) URL.")
    query = f"{topic} {expertise} Nigeria expert researcher professor analyst official profile"
    timeout = httpx.Timeout(20, connect=5)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True, max_redirects=4) as client:
        response = await client.get(
            base + "/search",
            params={"q": query, "format": "json", "language": "en"},
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        )
        response.raise_for_status()
        payload = response.json()
        results = payload.get("results") or []
        candidates = []
        seen = set()
        for result in results:
            if len(candidates) >= max(1, min(limit, 12)):
                break
            url = str(result.get("url") or "").strip()
            if not _public_candidate_url(url):
                continue
            host = (urlsplit(url).hostname or "").casefold()
            if url in seen:
                continue
            seen.add(url)
            if not await _robots_allows(client, url):
                continue
            try:
                page = await client.get(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
                if not page.is_success or "text/html" not in page.headers.get("content-type", "").casefold():
                    continue
                if len(page.content) > 2_000_000:
                    continue
                final_url = str(page.url)
                if not _public_candidate_url(final_url) or (urlsplit(final_url).hostname or "").casefold() != host:
                    continue
                extracted = trafilatura.extract(
                    page.text, include_comments=False, include_tables=False,
                    favor_precision=True, deduplicate=True,
                ) or ""
                if len(extracted) < 300:
                    continue
                metadata = extract_metadata(page.text)
                title = (metadata.title if metadata else None) or str(result.get("title") or "").strip()
                publisher = (metadata.sitename if metadata else None) or host
                score, matched = _relevance(f"{title} {extracted[:8000]}", f"{topic} {expertise}")
                emails = sorted(set(re.findall(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", extracted, flags=re.I)))
                public_emails = [
                    address for address in emails
                    if address.casefold().rsplit("@", 1)[-1] == host or
                       host.endswith("." + address.casefold().rsplit("@", 1)[-1])
                    if validate_public_professional_email(address, "public_professional")
                ]
                candidates.append({
                    "title": title,
                    "name_hint": title.split(" | ")[0].split(" – ")[0][:240],
                    "publisher": publisher,
                    "source_url": final_url,
                    "source_type": "institution_directory" if any(x in host for x in (".edu", ".gov", ".org")) else "official_profile",
                    "snippet": str(result.get("content") or "")[:1200],
                    "evidence_excerpt": extracted[:1800],
                    "relevance_score": score,
                    "matched_terms": matched,
                    "public_professional_emails": public_emails,
                    "contact_source_url": final_url if public_emails else None,
                    "verification_status": "unreviewed",
                    "limitations": [
                        "Search ranking is not proof of expertise.",
                        "Credentials must be checked against the linked source and any independent professional record.",
                        "Email addresses are candidates only and must be manually checked as professional contact routes.",
                    ],
                })
            except (httpx.HTTPError, ValueError):
                continue
        return {
            "query": query,
            "provider": "self-hosted SearXNG",
            "candidate_count": len(candidates),
            "ai_synthesis": "not_configured",
            "candidates": sorted(candidates, key=lambda item: item["relevance_score"], reverse=True),
            "warning": "These are research leads, not verified credentials or approved invitees. No invitations have been sent.",
        }
