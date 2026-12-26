from __future__ import annotations

from typing import Any

import httpx

from app.config import SUPABASE_PUBLISHABLE_KEY, SUPABASE_URL


class PublicDataError(RuntimeError):
    """A safe, public-data read failed."""


def call_public_rpc(
    function_name: str,
    payload: dict[str, Any],
    *,
    client: httpx.Client | None = None,
) -> Any:
    """Call a narrowly scoped, read-only Supabase RPC for the public website.

    The configured key is a public/anon key, never a service-role key. The RPCs
    enforce editorial freshness and expose only explicitly selected fields.
    """
    if not SUPABASE_URL or not SUPABASE_PUBLISHABLE_KEY:
        raise PublicDataError("Public Supabase data access is not configured.")
    if not function_name.startswith("api_public_") or not function_name.replace("_", "").isalnum():
        raise ValueError("Unsupported public data function.")

    own_client = client is None
    api = client or httpx.Client(timeout=httpx.Timeout(15.0, connect=5.0))
    try:
        response = api.post(
            f"{SUPABASE_URL}/rest/v1/rpc/{function_name}",
            json=payload,
            headers={
                "apikey": SUPABASE_PUBLISHABLE_KEY,
                "Authorization": f"Bearer {SUPABASE_PUBLISHABLE_KEY}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        if response.status_code >= 400:
            # Do not return provider response bodies: they can expose schema details.
            raise PublicDataError(
                f"Public newsroom data service returned HTTP {response.status_code}."
            )
        try:
            return response.json()
        except ValueError as exc:
            raise PublicDataError("Public newsroom data service returned invalid JSON.") from exc
    except httpx.TimeoutException as exc:
        raise PublicDataError("Public newsroom data service timed out.") from exc
    except httpx.HTTPError as exc:
        raise PublicDataError("Public newsroom data service could not be reached.") from exc
    finally:
        if own_client:
            api.close()
