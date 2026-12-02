"""Mocked native-wire regression; not an inference or product acceptance."""
import json

import httpx
import pytest

from backend.tests.test_reference_reasoner import (
    effective_reference_context,
    reasoner_with_transport,
    run_reference,
    native_communication_rows,
    replace_native_communication_rows,
)


@pytest.mark.parametrize('collision', ['within_batch', 'across_batches'])
@pytest.mark.parametrize('recoverable', [True, False])
def test_communication_identity_is_checked_before_stage_acceptance(
    monkeypatch, caplog, collision, recoverable
):
    instance, prepared, observed = reasoner_with_transport(monkeypatch)
    provider = instance.client._transport.handler
    rejected_replies = []

    def respond(request):
        response = provider(request)
        if request.url.path.endswith('/show'):
            return response
        payload = json.loads(request.content)
        context = effective_reference_context(payload['messages'])
        if context['output_fields_for_this_stage'] != ['communication']:
            return response
        body = response.json()
        choice = json.loads(body['message']['content'])
        rows = native_communication_rows(choice)
        if not rows or (recoverable and rejected_replies):
            return response
        if collision == 'across_batches':
            known = next((row for row in context['known_communication']
                          if row['id'].startswith('extra:')
                          and any(candidate['producer_device_id'] != row['producer_device_id']
                                  and candidate['id'].startswith('extra:') for candidate in rows)), None)
            if known is None:
                return response
            row = next(candidate for candidate in rows
                       if candidate['producer_device_id'] != known['producer_device_id']
                       and candidate['id'].startswith('extra:'))
            row['id'] = known['id']
            replace_native_communication_rows(choice, rows)
            native = json.dumps(choice)
        else:
            # Duplicate an actual raw JSON object key. Constructing a Python
            # dict with two keys would silently erase the invalid occurrence.
            entries = choice.get('communication_by_id', {})
            if not entries:
                return response
            key, row = next(iter(entries.items()))
            native = json.dumps(choice)
            marker = '"communication_by_id": {'
            assert native.count(marker) == 1
            native = native.replace(marker, marker + json.dumps(key) + ': ' + json.dumps(row) + ', ', 1)
            assert native.count(json.dumps(key) + ':') >= 2
        rejected_replies.append(native)
        return httpx.Response(200, json={**body, 'message': {'content': native}})

    monkeypatch.setattr(instance.client._transport, 'handler', respond)
    if recoverable:
        result = run_reference(instance, prepared)
        assert len(rejected_replies) == 1
        communications = result['proposal']['communication']
        assert len(communications) == len({row['id'] for row in communications}) == 3
        assert result['source_evidence'] == prepared['source_evidence']
        assert result['canonical_writes'] is False and result['approval_required']
        # The accepted request still has its exact dependent response binding.
        by_name = {row['signal_name']: row for row in communications}
        assert by_name['response']['request_communication_id'] == by_name['request']['id']
    else:
        with pytest.raises(ValueError, match=('Doppelter Schlüssel' if collision == 'within_batch' else 'Zusatznachrichten benötigen eindeutige neue Identitäten')):
            run_reference(instance, prepared)
        assert len(rejected_replies) == 2, 'Only the existing bounded stage retry is allowed.'

    first = next(index for index, context in enumerate(observed)
                 if context['planning_stage'] == 'Fachliche Kommunikation')
    assert all(context['planning_stage'] == 'Fachliche Kommunikation'
               for context in observed[first:]), 'Do not discard and regenerate preceding valid stages.'
    errors = [json.loads(row.message.split('Native reference validation failed: ', 1)[1])
              for row in caplog.records if row.message.startswith('Native reference validation failed: ')]
    assert len(errors) == len(rejected_replies)
    assert {row['response'] for row in errors} == set(rejected_replies)
    expected_error = ('Doppelter Schlüssel' if collision == 'within_batch' else 'Zusatznachrichten benötigen eindeutige neue Identitäten')
    assert all(expected_error in row['error'] for row in errors)
    assert all(row['stage'] == 'Fachliche Kommunikation' for row in errors)
    assert not any(row.message.startswith('Native reference profile repair requested:')
                   for row in caplog.records)
