import pytest

from app.services.llm_provider import OllamaStructuredProvider


class FakeResponse:
    def __init__(self, content):
        self.content = content
        self.status_checked = False

    def raise_for_status(self):
        self.status_checked = True

    def json(self):
        return {"message": {"content": self.content}}


class FakeClient:
    def __init__(self, response):
        self.response = response
        self.calls = []

    async def post(self, url, json):
        self.calls.append({"url": url, "json": json})
        return self.response


@pytest.mark.asyncio
async def test_provider_contract_returns_structured_json_and_uses_local_ollama():
    response = FakeResponse('{"summary":"Source-backed draft","summary_source_ids":["a1"]}')
    client = FakeClient(response)
    provider = OllamaStructuredProvider(base_url="http://ollama:11434", model="local-news-model")

    result = await provider.complete_json(
        client,
        [{"role": "user", "content": "Prepare an evidence-cited brief."}],
        temperature=0.05,
    )

    assert result == {"summary": "Source-backed draft", "summary_source_ids": ["a1"]}
    assert response.status_checked is True
    assert client.calls[0]["url"] == "http://ollama:11434/api/chat"
    assert client.calls[0]["json"]["model"] == "local-news-model"
    assert client.calls[0]["json"]["format"] == "json"
    assert client.calls[0]["json"]["options"]["temperature"] == 0.05


@pytest.mark.asyncio
async def test_provider_rejects_non_object_structured_responses():
    provider = OllamaStructuredProvider(base_url="http://ollama:11434", model="local-news-model")
    client = FakeClient(FakeResponse('["not","an","object"]'))
    with pytest.raises(ValueError, match="JSON object"):
        await provider.complete_json(client, [{"role": "user", "content": "test"}])
