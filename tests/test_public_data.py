import json

import httpx
import pytest

from app.services import public_data


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_public_rpc_sends_public_anon_authorization(monkeypatch):
    monkeypatch.setattr(public_data, "SUPABASE_URL", "https://news.example.supabase.co")
    monkeypatch.setattr(public_data, "SUPABASE_ANON_KEY", "public-anon-key")
    captured = {}

    def handler(request):
        captured["url"] = str(request.url)
        captured["apikey"] = request.headers.get("apikey")
        captured["authorization"] = request.headers.get("Authorization")
        captured["body"] = json.loads(request.content)
        return httpx.Response(200, json=[{"story_id": "story-1"}])

    result = public_data.call_public_rpc(
        "api_public_news",
        {"p_limit": 8, "p_category": "Politics", "p_search": None},
        client=_client(handler),
    )

    assert captured["url"] == "https://news.example.supabase.co/rest/v1/rpc/api_public_news"
    assert captured["apikey"] == "public-anon-key"
    assert captured["authorization"] == "Bearer public-anon-key"
    assert captured["body"]["p_limit"] == 8
    assert result == [{"story_id": "story-1"}]


def test_public_rpc_rejects_non_public_function_names():
    with pytest.raises(ValueError, match="Unsupported public data function"):
        public_data.call_public_rpc("api_private_admin", {})


def test_public_rpc_does_not_leak_provider_error_body(monkeypatch):
    monkeypatch.setattr(public_data, "SUPABASE_URL", "https://news.example.supabase.co")
    monkeypatch.setattr(public_data, "SUPABASE_ANON_KEY", "public-anon-key")

    def handler(_request):
        return httpx.Response(403, text="internal schema detail and secret-like material")

    with pytest.raises(public_data.PublicDataError) as error:
        public_data.call_public_rpc("api_public_schedule", {}, client=_client(handler))

    assert "HTTP 403" in str(error.value)
    assert "internal schema detail" not in str(error.value)


def test_public_rpc_requires_url_and_public_key(monkeypatch):
    monkeypatch.setattr(public_data, "SUPABASE_URL", "")
    monkeypatch.setattr(public_data, "SUPABASE_ANON_KEY", "")

    with pytest.raises(public_data.PublicDataError, match="not configured"):
        public_data.call_public_rpc("api_public_schedule", {})
