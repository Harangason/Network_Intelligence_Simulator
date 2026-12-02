"""Mock-wire path/key negatives; no real inference or native acceptance."""
from copy import deepcopy
import json

import httpx
import pytest

from backend.tests.test_reference_reasoner import (
    effective_reference_context, only_authored_feedback_requires_review,
    reasoner_with_transport, run_reference,
)


def corrupt_native_raw(choice, case):
    """Inject duplicate raw object keys without ever overwriting via a dict."""
    raw = json.dumps(choice)
    if case == 'encoding_data':
        primary = next(iter(choice['primary_measurement_slots'].values()))
        encoding = json.dumps(primary['encoding'])
        data = json.dumps(primary['encoding']['data'])
        extra = data[1:-1]
        duplicate = '{"duplicate_probe": 1, "duplicate_probe": 2' + (', ' + extra if extra else '') + '}'
        original = '"data": ' + data
        assert original in encoding and encoding in raw
        corrupted_encoding = encoding.replace(original, '"data": ' + duplicate, 1)
        raw = raw.replace(encoding, corrupted_encoding, 1)
        return raw, 'duplicate_probe'
    if case == 'root_communication_by_id':
        assert raw.endswith('}') and '"communication_by_id":' in raw
        return raw[:-1] + ', "communication_by_id": {}}', 'communication_by_id'
    if case == 'invalid_direct_key':
        entries = json.dumps(choice['communication_by_id'])
        extra = entries[1:-1]
        duplicate = '{"bad key": {}, "bad key": {}' + (', ' + extra if extra else '') + '}'
        original = '"communication_by_id": ' + entries
        assert original in raw
        return raw.replace(original, '"communication_by_id": ' + duplicate, 1), 'bad key'
    raise AssertionError('Unknown test case')


@pytest.mark.parametrize('case', ['encoding_data', 'root_communication_by_id', 'invalid_direct_key'])
def test_non_message_duplicate_never_creates_identity_correction(monkeypatch, case):
    instance, prepared, observed = reasoner_with_transport(monkeypatch)
    provider = instance.client._transport.handler
    failures, followups, saved = [], [], []

    class CheckpointSpy:
        def path_for(self, payload):
            return 'synthetic-only'
        def read(self, path):
            return None
        def save(self, path, body):
            saved.append(deepcopy(body))

    async def source_checkpoints(*args, **kwargs):
        return CheckpointSpy()

    monkeypatch.setattr(instance, '_source_checkpoints', source_checkpoints)

    def respond(request):
        response = provider(request)
        if request.url.path.endswith('/show'):
            return response
        payload = json.loads(request.content)
        context = effective_reference_context(payload['messages'])
        if context['output_fields_for_this_stage'] != ['communication']:
            return response
        if failures and not followups:
            first = failures[0]
            assert context['planning_stage'] == first['context']['planning_stage']
            assert context['original_source'] == first['context']['original_source'] == prepared['source_evidence']['source_text']
            assert context['producer_device_ids_for_this_stage'] == first['context']['producer_device_ids_for_this_stage']
            assert context['communication_page'] == first['context']['communication_page']
            assert context['known_communication'] == first['context']['known_communication']
            assert context['current_candidate'] == first['context']['current_candidate']
            assert payload['messages'][-2] == {'role': 'assistant', 'content': first['raw']}
            feedback = payload['messages'][-1]['content']
            assert 'Doppelter Schlüssel in der Modellantwort: ' + first['key'] in feedback
            assert 'nis_communication_correction=' not in feedback
            followups.append(deepcopy(context))
            return response
        if failures:
            return response
        body = response.json()
        choice = json.loads(body['message']['content'])
        assert choice.get('primary_measurement_slots')
        raw, key = corrupt_native_raw(choice, case)
        assert raw.count(json.dumps(key) + ':') >= 2
        failures.append({'context': deepcopy(context), 'raw': raw, 'key': key})
        body['message']['content'] = raw
        return httpx.Response(200, json=body)

    monkeypatch.setattr(instance.client._transport, 'handler', respond)
    result = run_reference(instance, prepared)
    assert len(failures) == len(followups) == 1
    assert all(item.get('message', {}).get('content') != failures[0]['raw'] for item in saved)
    calls = result['model_calls']
    rejected = [index for index, call in enumerate(calls)
                if call.get('stage') == 'Fachliche Kommunikation' and call.get('validation_status') == 'REJECTED']
    assert len(rejected) == 1
    assert 'Doppelter Schlüssel in der Modellantwort: ' + failures[0]['key'] in calls[rejected[0]]['validation_error']
    assert calls[rejected[0] + 1]['stage'] == 'Fachliche Kommunikation'
    assert calls[rejected[0] + 1]['validation_status'] == 'VALIDATED'
    assert result['status'] == 'REVIEW_REQUIRED' and result['canonical_writes'] is False
    assert result['approval_required'] is True
    assert result['source_evidence'] == prepared['source_evidence']
    assert {row['signal_name'] for row in result['proposal']['communication']} == {'temperature', 'request', 'response'}
    assert len(result['proposal']['communication']) == 3
    assert only_authored_feedback_requires_review(result)
    assert observed
