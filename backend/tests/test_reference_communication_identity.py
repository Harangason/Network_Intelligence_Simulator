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
            known = context['known_communication']
            if not known:
                return response
            # A different selected producer reuses an already accepted identity.
            assert rows[0]['producer_device_id'] != known[0]['producer_device_id']
            rows[0]['id'] = known[0]['id']
        else:
            rows.append(dict(rows[0]))
        replace_native_communication_rows(choice, rows)
        native = json.dumps(choice)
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
        with pytest.raises(ValueError, match='doppelte oder leere Identität'):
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
    assert all(row['stage'] == 'Fachliche Kommunikation' for row in errors)
    assert not any(row.message.startswith('Native reference profile repair requested:')
                   for row in caplog.records)
