from __future__ import annotations

import asyncio
import html
import re
from datetime import datetime, timezone
from urllib.parse import quote

import httpx
from bs4 import BeautifulSoup

API_URL = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "234NewsResearchBot/0.1 (https://github.com/28royalpapi/234-News; media research)"


def clean_metadata(value: dict | None, key: str) -> str:
    raw = (value or {}).get(key, {})
    if isinstance(raw, dict):
        raw = raw.get("value", "")
    if not raw:
        return ""
    return BeautifulSoup(html.unescape(str(raw)), "html.parser").get_text(" ", strip=True).strip()


def describe_attribution_requirements(
    attribution_flag: str, creator: str | None, licence_name: str
) -> str:
    """Turn Commons' boolean attribution flag into an actionable editor-facing note."""
    flag = (attribution_flag or "").strip().casefold()
    credit = (creator or "creator not supplied").strip()
    licence = (licence_name or "licence details not supplied").strip()
    if flag in {"false", "0", "no"}:
        return (
            "Wikimedia metadata indicates that attribution is not required. "
            f"Voluntary creator credit: {credit}. Confirm the file-page rights statement before use."
        )
    if flag in {"true", "1", "yes"}:
        return (
            f"Attribution is required. Credit: {credit}. Licence: {licence}. "
            "Confirm the exact attribution wording and conditions on the file page."
        )
    if attribution_flag and attribution_flag.strip():
        return attribution_flag.strip()
    return (
        f"Attribution terms are not supplied by metadata. Creator: {credit}; "
        f"licence: {licence}. Inspect the original file page and document the required credit."
    )


def map_license(short_name: str, url: str, copyrighted: str) -> str:
    combined = f"{short_name} {url}".lower()
    if copyrighted.lower() in {"false", "0", "no"} or "public domain" in combined or "cc0" in combined:
        return "public_domain"
    if "by-sa" in combined:
        return "cc_by_sa"
    if "by-nc" in combined:
        return "cc_by_nc"
    if "by-nd" in combined:
        return "cc_by_nd"
    if "by 4" in combined or "by 3" in combined or "cc by" in combined:
        return "cc_by"
    if short_name or url:
        return "licence_identified_review_required"
    return "unknown"


def normalise_visual_media_type(media_type: str | None, source_url: str | None = None) -> str | None:
    """Accept actual still images, vector drawings and video; reject documents/audio."""
    value = str(media_type or "").strip().lower()
    if value not in {"bitmap", "drawing", "video"}:
        return None
    path = (source_url or "").split("?", 1)[0].lower()
    if value in {"bitmap", "drawing"} and path.endswith((".pdf", ".djvu", ".epub", ".odt")):
        return None
    return value


def parse_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)
    except ValueError:
        return None


def commons_search_params(query: str, media_type: str, limit: int) -> dict:
    if media_type not in {"bitmap", "video"}:
        raise ValueError("Commons media type must be bitmap or video")
    return {
        "action": "query",
        "format": "json",
        "formatversion": "2",
        "generator": "search",
        "gsrsearch": f"{query} filetype:{media_type}",
        "gsrnamespace": "6",
        "gsrlimit": str(limit),
        "prop": "imageinfo",
        "iiprop": "url|timestamp|extmetadata|mediatype",
        "iiurlwidth": "900",
    }


async def _commons_search(client: httpx.AsyncClient, query: str, media_type: str, limit: int) -> list[dict]:
    params = commons_search_params(query, media_type, limit)
    response = await client.get(API_URL, params=params)
    if response.status_code in {429, 503}:
        try:
            retry_after = min(int(response.headers.get("Retry-After", "2") or "2"), 10)
        except (TypeError, ValueError):
            retry_after = 2
        await asyncio.sleep(max(1, retry_after))
        response = await client.get(API_URL, params=params)
    response.raise_for_status()
    return response.json().get("query", {}).get("pages", [])


async def search_commons(query: str, limit: int = 8) -> list[dict]:
    query = " ".join(query.split()).strip()
    if len(query) < 2:
        raise ValueError("Search query must contain at least two characters")
    limit = max(1, min(limit, 12))
    async with httpx.AsyncClient(
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        timeout=httpx.Timeout(20.0),
    ) as client:
        image_pages, video_pages = await asyncio.gather(
            _commons_search(client, query, "bitmap", limit),
            _commons_search(client, query, "video", limit),
        )
    pages_by_title = {}
    for page in image_pages + video_pages:
        pages_by_title[page.get("title", "")] = page
    pages = list(pages_by_title.values())

    results = []
    for page in pages:
        infos = page.get("imageinfo") or []
        if not infos:
            continue
        info = infos[0]
        meta = info.get("extmetadata") or {}
        license_name = clean_metadata(meta, "LicenseShortName")
        license_url = clean_metadata(meta, "LicenseUrl")
        artist = clean_metadata(meta, "Artist") or clean_metadata(meta, "Credit")
        description = (
            clean_metadata(meta, "ImageDescription")
            or clean_metadata(meta, "ObjectName")
            or page.get("title", "").replace("File:", "")
        )
        original_url = info.get("url")
        media_type = normalise_visual_media_type(info.get("mediatype"), original_url)
        if not original_url or media_type is None:
            continue
        file_title = page.get("title", "").replace(" ", "_")
        file_page = "https://commons.wikimedia.org/wiki/" + quote(file_title)
        attribution = describe_attribution_requirements(
            clean_metadata(meta, "AttributionRequired"), artist, license_name
        )
        results.append({
            "title": page.get("title", "").replace("File:", ""),
            "media_type": media_type,
            "source_url": original_url,
            "thumbnail_url": info.get("thumburl") or original_url,
            "source_page_url": file_page,
            "creator": artist or None,
            "file_upload_timestamp": parse_timestamp(info.get("timestamp")),
            "description": description,
            "licence_status": map_license(
                license_name, license_url, clean_metadata(meta, "Copyrighted")
            ),
            "licence_name": license_name,
            "licence_url": license_url,
            "attribution_requirements": attribution,
            "reuse_approved": False,
            "illustrative_only": True,
            "rights_note": "Candidate only. Check file page, licence terms, attribution and event relevance before broadcast.",
        })
    return results
