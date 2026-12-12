from app.services.meeting_provider import LiveKitMeetingProvider, _valid_endpoint


def test_production_meeting_endpoints_require_trusted_secure_schemes():
    assert _valid_endpoint("https://livekit.example.org", {"https", "http"}, production=True)
    assert _valid_endpoint("wss://livekit.example.org", {"wss", "ws"}, production=True)
    assert not _valid_endpoint("http://livekit.example.org", {"https", "http"}, production=True)
    assert not _valid_endpoint("ws://livekit.example.org", {"wss", "ws"}, production=True)


def test_meeting_endpoints_reject_credentials_and_malformed_urls():
    assert not _valid_endpoint("https://user:pass@example.org", {"https"}, production=False)
    assert not _valid_endpoint("not a url", {"https"}, production=False)
    assert not _valid_endpoint("https:///missing-host", {"https"}, production=False)


def test_livekit_provider_fails_closed_when_not_configured(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    provider = LiveKitMeetingProvider(
        api_url="http://127.0.0.1:7880",
        public_url="ws://127.0.0.1:7880",
        api_key="",
        api_secret="",
    )
    assert provider.configured is False
