from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone

from app.services.crawler import discover_and_crawl


SOURCES = [
    ("Channels Television", "https://www.channelstv.com/"),
    ("Premium Times", "https://www.premiumtimesng.com/"),
    ("TheCable", "https://www.thecable.ng/"),
    ("BusinessDay", "https://businessday.ng/"),
    ("NBS", "https://www.nigerianstat.gov.ng/"),
]


async def main() -> int:
    results = []
    for name, url in SOURCES:
        record = {
            "source": name,
            "url": url,
            "started_at": datetime.now(timezone.utc).isoformat(),
        }
        try:
            articles = await discover_and_crawl(url, name, limit=3)
            record["status"] = "retrieved" if articles else "no_items"
            record["articles"] = [
                {
                    "title": article.title,
                    "url": article.url,
                    "published_at": article.published_at.isoformat() if article.published_at else None,
                    "updated_at": article.updated_at.isoformat() if article.updated_at else None,
                    "word_count": len(article.text.split()),
                    "feed_summary_only": article.feed_summary,
                    "extraction_method": article.extraction_method,
                }
                for article in articles
            ]
        except Exception as exc:
            record["status"] = "failed"
            record["error"] = f"{type(exc).__name__}: {exc}"[:1200]
        results.append(record)
        print(json.dumps(record, ensure_ascii=False))
    successful = sum(1 for row in results if row["status"] == "retrieved")
    print(json.dumps({
        "completed_at": datetime.now(timezone.utc).isoformat(),
        "sources_tested": len(results),
        "sources_with_articles": successful,
        "articles_retrieved": sum(len(row.get("articles", [])) for row in results),
        "results": results,
    }, ensure_ascii=False, indent=2))
    return 0 if successful >= 1 else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
