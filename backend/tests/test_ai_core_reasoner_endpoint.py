"""Only the configured internal gateway is added; no model inference."""
import asyncio

import pytest

from backend.nis.agent.orchestration.local_reasoner import LocalEngineeringReasoner


@pytest.mark.parametrize('url', ['http://ai-gateway:11436/v1', 'http://ai-gateway:11436/v1/'])
def test_reasoner_accepts_the_exact_internal_gateway(monkeypatch, url):
    monkeypatch.setenv('LOCAL_AI_BASE_URL', url)
    reasoner = LocalEngineeringReasoner()
    assert reasoner.chat_url == 'http://ai-gateway:11436/api/chat'
    asyncio.run(reasoner.client.aclose())


@pytest.mark.parametrize('url', [
    'http://ai-gateway:11434/v1', 'https://ai-gateway:11436/v1',
    'http://ai-gateway.evil:11436/v1', 'http://user:password@ai-gateway:11436/v1',
    'http://ai-gateway:11436/other', 'http://ai-gateway:11436/v1?redirect=remote',
    'http://remote.example:11436/v1',
])
def test_reasoner_keeps_foreign_endpoints_and_gateway_variants_blocked(monkeypatch, url):
    monkeypatch.setenv('LOCAL_AI_BASE_URL', url)
    with pytest.raises(ValueError, match='lokalen Modelldienst'):
        LocalEngineeringReasoner()
