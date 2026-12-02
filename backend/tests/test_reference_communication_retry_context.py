"""Mocked transport regression for source-independent page collision recovery."""
from collections import Counter
from copy import deepcopy
import json

import httpx
import pytest

from backend.tests.test_reference_reasoner import reasoner_with_transport, run_reference, effective_reference_context
from backend.tests.test_reference_communication_pagination import expanded_design
from backend.tests.test_reference_reasoner import native_communication_rows, replace_native_communication_rows


@pytest.mark.parametrize('collision', ['accepted_page', 'within_new_page'])
@pytest.mark.parametrize('recoverable', [True, False])
def test_reference_collision_retry_identifies_authoritative_identity_scope(monkeypatch, caplog, collision, recoverable):
    instance, prepared, observed = reasoner_with_transport(monkeypatch, design_factory=expanded_design)
    provider = instance.client._transport.handler
    rejected = []
    corrections = []

    accepted_row, collision_id = [], []
    first_context = []
    def respond(request):
        response = provider(request)
        if request.url.path.endswith('/show'):
            return response
        payload = json.loads(request.content)
        context = effective_reference_context(payload['messages'])
        if context['output_fields_for_this_stage'] != ['communication']:
            return response
        body = response.json()
        value = json.loads(body['message']['content'])
        if collision == 'accepted_page' and not context['communication_page']:
            row = next((row for row in native_communication_rows(value)
                        if row['id'].startswith('extra:')), None)
            if row is not None:
                accepted_row[:] = [deepcopy(row)]
            return response
        if corrections:
            return response
        if rejected:
            error = ('Doppelter Schlüssel' if collision == 'within_new_page'
                     else 'Zusatznachrichten benötigen eindeutige neue Identitäten')
            assert error in payload['messages'][-1]['content']
            assert payload['messages'][-2] == {'role': 'assistant', 'content': rejected[-1]}
            assert context['producer_device_ids_for_this_stage'] == first_context[0]['producer_device_ids_for_this_stage']
            assert context['communication_page'] == first_context[0]['communication_page']
            assert context['known_communication'] == first_context[0]['known_communication']
            assert context['original_source'] == first_context[0]['original_source'] == prepared['source_evidence']['source_text']
            # Keep the original structured correction contract. Current product
            # rejects these cases before constructing it; this remains a RED
            # contract finding rather than being replaced by weaker feedback.
            marker = '\nnis_communication_correction='
            assert marker in payload['messages'][-1]['content']
            correction = json.loads(payload['messages'][-1]['content'].split(marker, 1)[1])
            assert correction['selected_producer_device_ids'] == context['producer_device_ids_for_this_stage']
            assert correction['communication_page'] == context['communication_page']
            assert correction['already_accepted_message_count'] == len(context['known_communication'])
            assert correction['duplicate_ids_in_new_page'] == ([collision_id[0]] if collision == 'within_new_page' else [])
            assert [row['id'] for row in correction['collisions_with_accepted_messages_read_only']] == ([collision_id[0]] if collision == 'accepted_page' else [])
            corrections.append(correction)
            if recoverable:
                return response
        if collision == 'accepted_page':
            if not accepted_row:
                return response
            row = deepcopy(accepted_row[0])
            assert row['id'].startswith('extra:')
            assert any(item['id'] == row['id'] for item in context['known_communication'])
            assert row['producer_device_id'] in context['producer_device_ids_for_this_stage']
            collision_id[:] = [row['id']]
            replace_native_communication_rows(value, [row], complete=True)
            content = json.dumps(value)
        else:
            entries = value.get('communication_by_id', {})
            if not entries:
                return response
            key, row = next(iter(entries.items()))
            collision_id[:] = ['extra:' + key]
            content = json.dumps(value)
            marker = '"communication_by_id": {'
            assert content.count(marker) == 1
            content = content.replace(marker, marker + json.dumps(key) + ': ' + json.dumps(row) + ', ', 1)
            assert content.count(json.dumps(key) + ':') >= 2
        if not first_context:
            first_context.append(deepcopy(context))
        rejected.append(content)
        return httpx.Response(200, json={**body, 'message': {'content': content}})

    monkeypatch.setattr(instance.client._transport, 'handler', respond)
    if recoverable:
        result = run_reference(instance, prepared)
        assert len(rejected) == len(corrections) == 1
        assert len(result['proposal']['communication']) == 9
        assert all(count == 1 for count in Counter(row['id'] for row in result['proposal']['communication']).values())
        assert result['source_evidence'] == prepared['source_evidence']
        assert result['canonical_writes'] is False and result['approval_required'] is True
    else:
        with pytest.raises(ValueError, match=('Doppelter Schlüssel' if collision == 'within_new_page' else 'Zusatznachrichten benötigen eindeutige neue Identitäten')):
            run_reference(instance, prepared)
        assert len(rejected) == 2 and len(corrections) == 1
        last = observed[-2:]
        assert last[0]['known_communication'] == last[1]['known_communication']
        assert last[0]['current_candidate'] == last[1]['current_candidate']
        assert not any(record.message.startswith('Native reference profile repair requested:') for record in caplog.records)
    assert any('Native reference validation failed:' in record.message for record in caplog.records)


def test_identity_feedback_is_bounded_and_does_not_rewrite_the_accepted_plan():
    from backend.nis.agent.orchestration.local_reasoner import _reference_communication_identity_correction

    known = [{'id': f'entry-{index}', 'producer_device_id': 'earlier-producer',
              'source_port_id': f'earlier-port-{index}', 'rationale': 'Unchanged authored reason.'}
             for index in range(10000)]
    proposed = [{'id': 'entry-9999'}, {'id': 'unaccepted-new'}, {'id': 'unaccepted-new'}]
    before = deepcopy((known, proposed))
    correction = _reference_communication_identity_correction(known, proposed, ['selected-producer'], 17)
    assert correction['already_accepted_message_count'] == 10000
    assert correction['collisions_with_accepted_messages_read_only'] == [{
        'id': 'entry-9999', 'producer_device_id': 'earlier-producer', 'source_port_id': 'earlier-port-9999'}]
    assert correction['duplicate_ids_in_new_page'] == ['unaccepted-new']
    assert 'already_accepted_message_ids' not in correction
    assert len(json.dumps(correction, ensure_ascii=False).encode()) < 2300
    assert (known, proposed) == before


def test_identity_feedback_does_not_override_a_different_validation_failure():
    from backend.nis.agent.orchestration.local_reasoner import _reference_communication_identity_correction

    assert _reference_communication_identity_correction([{'id': 'accepted'}], [{'id': 'new'}], ['producer'], 1) is None
