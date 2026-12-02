"""Actual public identity schema must bound native keys and forward references."""
import asyncio, json
from copy import deepcopy
import httpx
import pytest
from jsonschema import Draft202012Validator
from backend.nis.agent.orchestration import local_reasoner as reasoner, project_intake as intake
from backend.tests.test_reference_reasoner import reasoner_with_transport
from backend.tests.test_reference_communication_key_codec import ids, page


def test_private_key_boundary_fits_unchanged_public_message_identity():
    public = intake.ReferenceCommunication.model_json_schema()['properties']['id']
    limit = public['maxLength'] - len('extra:')
    identity = reasoner._reference_additional_communication_id('a' * limit)
    assert len(identity) == public['maxLength']
    Draft202012Validator(public).validate(identity)
    with pytest.raises(ValueError):
        reasoner._reference_additional_communication_id('a' * (limit + 1))


def test_oversized_forward_reference_is_rejected_before_checkpoint():
    limit = intake.ReferenceCommunication.model_json_schema()['properties']['id']['maxLength'] - len('extra:')
    response = {'producer_device_id':'sensor','consumer_device_ids':['controller'],
                'transmission_mode':'ON_REQUEST','request_source':'bus_message',
                'request_communication_id':'extra:' + 'r' * (limit + 1)}
    with pytest.raises(ValueError):
        reasoner._reference_expand_communication_page(page({'reply':response}),
            {'sensor':'measurement:source'}, ids())


def test_actual_native_grammar_and_request_keys_share_public_identity_limit(monkeypatch):
    planner, prepared, _ = reasoner_with_transport(monkeypatch)
    original = planner.client._transport.handler
    asyncio.run(planner.client.aclose())
    formats = []
    def handler(request):
        if request.url.path.endswith('/chat'):
            payload = json.loads(request.content)
            if 'communication_by_id' in payload.get('format', {}).get('properties', {}):
                formats.append(deepcopy(payload['format']))
        return original(request)
    planner.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    async def run():
        try:
            return await planner.plan_reference_design(prepared)
        finally:
            await planner.client.aclose()
    result = asyncio.run(run())
    assert result['status'] == 'REVIEW_REQUIRED' and formats
    maximum = intake.ReferenceCommunication.model_json_schema()['properties']['id']['maxLength']
    key_limit = maximum - len('extra:')
    request_schemas = []
    def visit(value):
        if isinstance(value, dict):
            if 'request_communication_id' in value.get('properties', {}):
                request_schemas.append(value['properties']['request_communication_id'])
            for child in value.values():
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)
    for schema in formats:
        key = schema['properties']['communication_by_id']['propertyNames']
        assert key['maxLength'] == key_limit
        Draft202012Validator(key).validate('a' * key_limit)
        assert not Draft202012Validator(key).is_valid('a' * (key_limit + 1))
        visit(schema)
    # Only bound ON_REQUEST/bus variants carry a private forward-key pattern.
    private = [entry for entry in request_schemas if any(
        item.get('pattern', '').startswith('^extra:') for item in entry.get('anyOf', []))]
    assert private
    for schema in private:
        Draft202012Validator(schema).validate('extra:' + 'r' * key_limit)
        assert not Draft202012Validator(schema).is_valid('extra:' + 'r' * (key_limit + 1))
