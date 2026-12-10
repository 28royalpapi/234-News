from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path

from app.services.media_research import search_commons


TOPICS = [
    {
        "query": "Nigeria oil refinery industrial facility",
        "story_id": "fabc73e4-4dfd-e7bc-40fa-adc7b397bce7",
        "relevance": "Illustrative context for a Nigerian oil-and-gas story; not event footage.",
    },
    {
        "query": "Nigeria agriculture greenhouse farming",
        "story_id": "d4d95b33-9de1-bcad-f4e5-1cc302e8ba35",
        "relevance": "Illustrative context for a proposed farm project; not proof the proposed project exists.",
    },
    {
        "query": "Nigeria electricity transmission infrastructure",
        "story_id": None,
        "relevance": "Illustrative power infrastructure reference only.",
    },
]


async def main() -> int:
    output = []
    for topic in TOPICS:
        record = {
            **topic,
            "queried_at": datetime.now(timezone.utc).isoformat(),
        }
        try:
            results = await search_commons(topic["query"], limit=4)
            record["status"] = "results" if results else "no_results"
            record["assets"] = results
        except Exception as exc:
            record["status"] = "failed"
            record["error"] = f"{type(exc).__name__}: {exc}"[:1200]
            record["assets"] = []
        output.append(record)
        print(json.dumps({
            "query": record["query"],
            "status": record["status"],
            "results": len(record["assets"]),
        }, ensure_ascii=False))

    payload = {
        "completed_at": datetime.now(timezone.utc).isoformat(),
        "provider": "Wikimedia Commons public MediaWiki API",
        "reuse_policy": "Every result remains unapproved. A licence label is metadata, not rights clearance.",
        "queries": output,
        "result_count": sum(len(item["assets"]) for item in output),
    }
    Path("live-media-results.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    print(json.dumps({
        "completed_at": payload["completed_at"],
        "queries": len(output),
        "result_count": payload["result_count"],
        "statuses": {item["query"]: item["status"] for item in output},
    }, ensure_ascii=False, indent=2))
    return 0 if payload["result_count"] > 0 else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
