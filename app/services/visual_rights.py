from __future__ import annotations

from collections.abc import Mapping
from urllib.parse import unquote, urlsplit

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
    if asset.licence_status == "public_domain" and not asset.license_url:
        parsed = urlsplit(asset.source_page_url)
        is_commons_file_page = (
            parsed.scheme == "https"
            and parsed.hostname == "commons.wikimedia.org"
            and unquote(parsed.path).startswith("/wiki/File:")
        )
        if not is_commons_file_page:
            raise ValueError(
                "A public-domain asset without a separate licence URL requires its official Wikimedia Commons file page."
            )
    elif asset.licence_status != "permission_granted" and not asset.license_url:
        raise ValueError("A reusable licence URL is required")
