"""Native payloads use design rules; interactive agents retain their real tools."""
import asyncio
from copy import deepcopy
import json

import httpx


def test_schema_only_planner_keeps_domain_rules_without_impossible_tool_dispatch(monkeypatch):
    from backend.tests.test_reference_reasoner import reasoner_with_transport, run_reference
    from backend.nis.engineering.communication.device_communication import FUNCTIONAL_DEVICE_DESIGN_RULES
    from backend.nis.engineering.structure.spatial_architecture import SPATIAL_DESIGN_RULES

    captured = []
    reasoner, prepared, _ = reasoner_with_transport(monkeypatch, capture=captured)
    original = deepcopy(prepared)
    result = run_reference(reasoner, prepared)
    assert captured and result['canonical_writes'] is False
    assert prepared == original
    for payload in captured:
        assert not payload.get('tools')
        system = payload['messages'][0]['content']
        assert FUNCTIONAL_DEVICE_DESIGN_RULES in system
        assert SPATIAL_DESIGN_RULES in system
        for action in ('inspect_spatial_architecture', 'validate_device_communication',
                'search_model', 'inspect_object', 'create_objects_via_proposal',
                'update_object_via_proposal'):
            assert action not in system, f'Unavailable tool instruction leaked into schema-only planner: {action}'


def test_interactive_agent_retains_spatial_and_functional_inspection_tools():
    from backend.nis.agent.orchestration.local_reasoner import LocalEngineeringReasoner
    from backend.nis.agent.context.agent_context import AgentContext

    captured = {}
    names = ('inspect_spatial_architecture', 'validate_device_communication')

    def handler(request):
        captured.update(json.loads(request.content))
        return httpx.Response(200, json={'message': {'content': '', 'tool_calls': [
            {'id': f'call-{index}', 'function': {'name': name, 'arguments': {}}}
            for index, name in enumerate(names)
        ]}})

    async def invoke():
        instance = LocalEngineeringReasoner()
        await instance.client.aclose()
        instance.chat_url = 'http://local.test/api/chat'
        instance.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        try:
            return await instance.next([{'role': 'user', 'content': 'Gerätekette und Raumcluster prüfen'}],
                AgentContext(active_project_id='planning-rules-tool-contract'), [
                    {'name': name, 'description': name, 'input_schema': {'type': 'object', 'properties': {}}}
                    for name in names])
        finally:
            await instance.close()

    result = asyncio.run(invoke())
    assert {call['name'] for call in result['calls']} == set(names)
    system = captured['messages'][0]['content']
    assert all(name in system for name in names)
    assert {tool['function']['name'] for tool in captured['tools']} == set(names)
