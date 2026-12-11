from __future__ import annotations

import asyncio
import email.utils
import json
import logging
import re
import urllib.robotparser
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urljoin, urlsplit

import feedparser
import httpx
import trafilatura
from bs4 import BeautifulSoup

from app.config import (
    CRAWL_TIMEOUT_SECONDS, CRAWL_USER_AGENT, ENABLE_BROWSER_CRAWLER,
)

logger = logging.getLogger(__name__)


@dataclass
class CrawledArticle:
    url: str
    title: str
    text: str
    author: str | None = None
    publisher: str | None = None
    published_at: datetime | None = None
    updated_at: datetime | None = None
    summary: str = ""
    feed_summary: bool = False
    extraction_method: str = "http_trafilatura"
    original_publisher_url: str | None = None


def _parse_date(value: Any) -> datetime | None:
    if not value:
        return None
    if isinstance(value, time_struct_type()):
        try:
            return datetime(*value[:6], tzinfo=timezone.utc)
        except (TypeError, ValueError):
            return None
    if isinstance(value, str):
        try:
            parsed = email.utils.parsedate_to_datetime(value)
            return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)
        except (TypeError, ValueError, OverflowError):
            try:
                parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
                return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)
            except ValueError:
                return None
    return None


def time_struct_type():
    import time
    return time.struct_time


async def _get(client: httpx.AsyncClient, url: str) -> httpx.Response:
    """Retrieve a page with bounded retries for transient network/server failures."""
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            response = await client.get(url, follow_redirects=True)
            if response.status_code == 429 or response.status_code in {500, 502, 503, 504}:
                if attempt < 2:
                    try:
                        retry_after = float(response.headers.get("Retry-After", "0"))
                    except (TypeError, ValueError):
                        retry_after = 0.0
                    delay = min(max(retry_after, 2 ** attempt), 8.0)
                    await asyncio.sleep(delay)
                    continue
            response.raise_for_status()
            return response
        except (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError) as exc:
            last_error = exc
            if attempt < 2:
                await asyncio.sleep(min(2 ** attempt, 4))
                continue
            raise
    if last_error:
        raise last_error
    raise httpx.HTTPError(f"Unable to retrieve {url}")


async def _robots(client: httpx.AsyncClient, base_url: str) -> urllib.robotparser.RobotFileParser:
    parts = urlsplit(base_url)
    robots_url = f"{parts.scheme}://{parts.netloc}/robots.txt"
    parser = urllib.robotparser.RobotFileParser()
    parser.set_url(robots_url)
    try:
        response = await client.get(robots_url, follow_redirects=True)
        if response.status_code < 400:
            parser.parse(response.text.splitlines())
        else:
            parser.parse([])
    except httpx.HTTPError:
        # A temporary robots retrieval failure is not treated as permission to crawl.
        parser.parse(["User-agent: *", "Disallow: /"])
    return parser


def _autodiscovered_feeds(html: str, base_url: str) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    values = []
    for tag in soup.find_all("link", href=True):
        kind = str(tag.get("type", "")).lower()
        rel = " ".join(tag.get("rel", [])).lower()
        if "rss" in kind or "atom" in kind or "alternate" in rel and ("rss" in kind or "atom" in kind):
            values.append(urljoin(base_url, tag["href"]))
    for path in ("/feed", "/feed/", "/rss", "/rss.xml", "/feed.xml", "/atom.xml"):
        values.append(urljoin(base_url, path))
    return list(dict.fromkeys(values))

def _merge_feed_urls(homepage_html: str, base_url: str, configured_feed_url: str | None) -> list[str]:
    discovered = _autodiscovered_feeds(homepage_html, base_url)
    if not configured_feed_url:
        return discovered
    parsed = urlsplit(configured_feed_url)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Configured feed URL must be an absolute HTTP(S) URL")
    return list(dict.fromkeys([configured_feed_url] + discovered))


async def _browser_extract(url: str) -> tuple[str, str, str] | None:
    if not ENABLE_BROWSER_CRAWLER:
        return None
    try:
        from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig, CacheMode
        config = BrowserConfig(headless=True, verbose=False)
        run_config = CrawlerRunConfig(cache_mode=CacheMode.BYPASS)
        async with AsyncWebCrawler(config=config) as crawler:
            result = await crawler.arun(url=url, config=run_config)
            markdown_obj = getattr(result, "markdown", "")
            markdown = getattr(markdown_obj, "raw_markdown", None) or str(markdown_obj or "")
            metadata = getattr(result, "metadata", None) or {}
            browser_title = (
                str(metadata.get("title") or "").strip()
                if isinstance(metadata, dict) else ""
            )
            if not browser_title:
                browser_title = str(getattr(result, "title", "") or "").strip()
            if browser_title and len(markdown.split()) >= 60:
                return browser_title, markdown, "crawl4ai"
    except Exception as exc:
        logger.info("Crawl4AI fallback failed for %s: %s", url, exc)

    try:
        from playwright.async_api import async_playwright
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page(user_agent=CRAWL_USER_AGENT)
            await page.goto(url, wait_until="domcontentloaded", timeout=int(CRAWL_TIMEOUT_SECONDS * 1000))
            browser_title = (await page.title()).strip()
            html = await page.content()
            await browser.close()
        text = trafilatura.extract(html, url=url, include_comments=False, include_tables=True) or ""
        if browser_title and len(text.split()) >= 60:
            return browser_title, text, "playwright_trafilatura"
    except Exception as exc:
        logger.info("Playwright fallback failed for %s: %s", url, exc)
    return None


def _extract_metadata(html: str, url: str) -> dict[str, Any]:
    metadata = trafilatura.extract_metadata(html, default_url=url)
    if not metadata:
        return {}
    return {
        "title": getattr(metadata, "title", None),
        "author": getattr(metadata, "author", None),
        "date": getattr(metadata, "date", None),
        "sitename": getattr(metadata, "sitename", None),
        "url": getattr(metadata, "url", None),
    }


async def _crawl_article(
    client: httpx.AsyncClient,
    robots: urllib.robotparser.RobotFileParser,
    url: str,
    feed_entry: Any = None,
    source_name: str = "",
) -> CrawledArticle | None:
    if not robots.can_fetch(CRAWL_USER_AGENT, url):
        logger.info("robots.txt disallows %s", url)
        return None
    try:
        response = await _get(client, url)
        html = response.text
    except (httpx.HTTPError, UnicodeError):
        html = ""

    title = ""
    author = None
    published = None
    updated = None
    original_url = None
    text = ""
    method = "http_trafilatura"
    if html:
        extracted = trafilatura.extract(
            html, url=url, include_comments=False, include_tables=True,
            include_links=False, favor_precision=True
        ) or ""
        meta = _extract_metadata(html, url)
        soup = BeautifulSoup(html, "html.parser")
        title = str(meta.get("title") or (soup.title.string if soup.title and soup.title.string else "")).strip()
        author = meta.get("author")
        published = _parse_date(meta.get("date"))
        modified_meta = soup.find("meta", attrs={"property": "article:modified_time"}) or soup.find("meta", attrs={"name": "last-modified"})
        updated = _parse_date(modified_meta.get("content")) if modified_meta else None
        canonical = soup.find("link", rel=re.compile("canonical", re.I), href=True)
        original_url = urljoin(url, canonical["href"]) if canonical else None
        text = extracted

    # Try browser retrieval even when the initial HTTP request fails or is blocked.
    if len(text.split()) < 60:
        rendered = await _browser_extract(url)
        if rendered:
            browser_title, text, method = rendered
            if browser_title:
                title = browser_title

    entry_title = str(getattr(feed_entry, "title", "") or "").strip()
    summary = str(getattr(feed_entry, "summary", "") or "")
    if not title:
        title = entry_title
    if not author:
        author = getattr(feed_entry, "author", None)
    if not published:
        published = _parse_date(getattr(feed_entry, "published_parsed", None) or getattr(feed_entry, "published", None))
    if not text and summary:
        text = BeautifulSoup(summary, "html.parser").get_text(" ", strip=True)
        method = "feed_summary"
        feed_summary = True
    else:
        feed_summary = False

    if not title or not text:
        return None
    return CrawledArticle(
        url=url,
        title=title,
        text=text,
        author=author,
        publisher=source_name or None,
        published_at=published,
        updated_at=updated,
        summary=summary,
        feed_summary=feed_summary,
        extraction_method=method,
        original_publisher_url=original_url,
    )


async def discover_and_crawl(source_url: str, source_name: str, limit: int = 8, feed_url: str | None = None) -> list[CrawledArticle]:
    headers = {"User-Agent": CRAWL_USER_AGENT, "Accept": "text/html,application/rss+xml,application/atom+xml,*/*"}
    timeout = httpx.Timeout(CRAWL_TIMEOUT_SECONDS)
    async with httpx.AsyncClient(headers=headers, timeout=timeout, max_redirects=5) as client:
        robots = await _robots(client, source_url)
        if not robots.can_fetch(CRAWL_USER_AGENT, source_url):
            raise PermissionError(f"robots.txt disallows crawling {source_url}")

        homepage = await _get(client, source_url)
        feed_urls = _merge_feed_urls(homepage.text, str(homepage.url), feed_url)
        entries: list[tuple[str, Any]] = []
        seen = set()
        source_host = urlsplit(source_url).netloc.lower()
        for feed_url in feed_urls:
            feed_robots = robots
            if urlsplit(feed_url).netloc.lower() != source_host:
                feed_robots = await _robots(client, feed_url)
            if not feed_robots.can_fetch(CRAWL_USER_AGENT, feed_url):
                continue
            try:
                response = await client.get(feed_url, follow_redirects=True)
                if response.status_code >= 400:
                    continue
                parsed = feedparser.parse(response.content)
                if not parsed.entries:
                    continue
                for entry in parsed.entries:
                    link = str(getattr(entry, "link", "") or "")
                    if link.startswith(("http://", "https://")) and link not in seen:
                        seen.add(link)
                        entries.append((link, entry))
                if len(entries) >= limit:
                    break
            except (httpx.HTTPError, Exception) as exc:
                logger.debug("Feed probe failed %s: %s", feed_url, exc)

        if not entries:
            sitemap_urls = [urljoin(source_url, "/sitemap.xml"), urljoin(source_url, "/sitemap_index.xml")]
            for sitemap_url in sitemap_urls:
                if not robots.can_fetch(CRAWL_USER_AGENT, sitemap_url):
                    continue
                try:
                    response = await client.get(sitemap_url, follow_redirects=True)
                    if response.status_code >= 400:
                        continue
                    root = ET.fromstring(response.content)
                    for node in root.iter():
                        if node.tag.endswith("loc") and node.text:
                            link = node.text.strip()
                            if link.startswith(("http://", "https://")) and link not in seen:
                                seen.add(link)
                                entries.append((link, None))
                    if entries:
                        break
                except Exception:
                    continue

        results = []
        for url, entry in entries[:limit]:
            try:
                article_robots = robots
                if urlsplit(url).netloc.lower() != source_host:
                    article_robots = await _robots(client, url)
                article = await _crawl_article(client, article_robots, url, entry, source_name)
                if article:
                    results.append(article)
            except Exception as exc:
                logger.info("Article crawl failed %s: %s", url, exc)
            await asyncio.sleep(0.25)
        return results
