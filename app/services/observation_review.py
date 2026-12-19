from __future__ import annotations


def latest_observation_review_summary(review_rows) -> dict[str, dict]:
    """Summarise the most recent review and count for each observation.

    The caller supplies rows ordered newest-first, allowing the first record
    encountered for each observation to remain its latest audit decision.
    """
    summary: dict[str, dict] = {}
    for review in review_rows:
        item = summary.setdefault(
            review.observation_id,
            {"latest_review": review, "review_count": 0},
        )
        item["review_count"] += 1
    return summary
