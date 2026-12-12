from __future__ import annotations

from collections.abc import Mapping

APPROVED_REUSABLE_LICENCES = {
    "permission_granted",
    "public_domain",
    "cc_by",
    "cc_by_sa",
    "licensed",
}
REQUIRED_REVIEW_CHECKS = (
    "source_page_checked",
    "licence_checked",
    "attribution_checked",
    "event_relevance_checked",
    "event_date_checked_or_unavailable",
)


def validate_visual_clearance(asset, review: Mapping[str, object]) -> None:
    """Reject rights clearance unless every separate editorial check is recorded.

    Reuse approval is deliberately independent of event authenticity:
    illustrative_only is not changed by this function.
    """
    missing = [name for name in REQUIRED_REVIEW_CHECKS if review.get(name) is not True]
    if missing:
        raise ValueError("Visual clearance requires completed checks: " + ", ".join(missing))
    if asset.licence_status not in APPROVED_REUSABLE_LICENCES:
        raise ValueError("Unknown, restricted or unreviewable licence cannot be cleared")
    if not asset.source_page_url or not str(asset.source_page_url).startswith(("https://", "http://")):
        raise ValueError("Original source page is required")
    if not (asset.attribution_requirements or "").strip():
        raise ValueError("Documented attribution requirements are required")
    if asset.licence_status != "permission_granted" and not asset.license_url:
        raise ValueError("A reusable licence URL is required")



def validate_event_authenticity(asset, review) -> None:
    """Only remove illustrative labeling after separate event verification."""
    required = (
        "event_date_confirmed",
        "event_location_confirmed",
        "depicts_reported_event",
    )
    missing = [name for name in required if getattr(review, name, False) is not True]
    if missing:
        raise ValueError(
            "Event-specific visual use requires confirmation of: " + ", ".join(missing)
        )
    if not asset.reuse_approved:
        raise ValueError("Broadcast reuse rights must be approved separately first")
    if not asset.creator or not asset.location or not asset.published_at:
        raise ValueError("Event-specific media requires creator, location and event date provenance")
    if not asset.source_page_url:
        raise ValueError("Original source page provenance is required")
