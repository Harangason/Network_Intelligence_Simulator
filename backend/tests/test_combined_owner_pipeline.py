"""Mock-wire integration only; no native inference, deployment or product write."""
from backend.tests.test_reference_reasoner import reasoner_with_transport, run_reference, effective_reference_context


def leave_authored_owner_open(candidate, context, payload, prepared):
    # Simulate an earlier unassigned NEW record; the design still contains
    # the explicit authored later owner decision, so no owner is fabricated.
    for row in candidate.get('devices', []):
        if row['kind'] in {'SENSOR', 'ACTUATOR'}:
            row['owner_device_id'] = None


def test_owner_stage_precedes_ports_preserves_authored_identity_and_array_communication(monkeypatch):
    captured = []
    instance, prepared, observed = reasoner_with_transport(monkeypatch, capture=captured, inventory_mutator=leave_authored_owner_open, derivation_mutator=leave_authored_owner_open)
    from backend.nis.engineering.goal_execution.progress import sink
    events = []
    token = sink.set(events.append)
    try:
        result = run_reference(instance, prepared)
    finally:
        sink.reset(token)
    owner_positions = [i for i, row in enumerate(observed) if row['owner_device_ids_for_this_stage']]
    port_positions = [i for i, row in enumerate(observed) if row['device_ids_for_this_stage'] and row['output_fields_for_this_stage'] == ['ports']]
    assert owner_positions and port_positions and max(owner_positions) < min(port_positions)
    original = observed[owner_positions[0]]['current_candidate']['devices']
    assert all(row.get('owner_device_id') is None for row in original if row['id'] in observed[owner_positions[0]]['owner_device_ids_for_this_stage'])
    # The final compiler namespaces IDs. Test identity across the owner stage
    # before that transformation and separately test the final named binding.
    post_owner = observed[port_positions[0]]['current_candidate']['devices']
    by_id = {row['id']: row for row in post_owner}
    controller = next(row['id'] for row in post_owner if row['kind'] == 'CONTROLLER')
    for row in original:
        if row['id'] in observed[owner_positions[0]]['owner_device_ids_for_this_stage']:
            assert by_id[row['id']]['owner_device_id'] == controller
        for field in ('id', 'name', 'kind', 'quantity'):
            assert by_id[row['id']][field] == row[field]
    result_devices = result['proposal']['devices']
    final_controller = next(row['id'] for row in result_devices if row['kind'] == 'CONTROLLER')
    by_name_kind = {(row['name'], row['kind']): row for row in result_devices}
    for row in original:
        if row['id'] in observed[owner_positions[0]]['owner_device_ids_for_this_stage']:
            assert by_name_kind[(row['name'], row['kind'])]['owner_device_id'] == final_controller
    communication = [payload for payload in captured if effective_reference_context(payload['messages'])['producer_device_ids_for_this_stage']]
    assert communication and all(payload['format']['properties']['communication_choices']['type'] == 'array'
        and payload['format']['properties']['communication_choices']['maxItems'] == 0
        and payload['format']['properties']['communication_by_id']['type'] == 'object' for payload in communication)
    assert len(result['proposal']['communication']) == 3
    assert result['canonical_writes'] is False


    calls = [row for row in result['model_calls'] if row.get('owner_device_ids')]
    assert calls and all(row['validation_status'] == 'VALIDATED' for row in calls)
    validated = [event['metadata'] for event in events if (event.get('metadata') or {}).get('source') == 'document_reference_validation' and event['metadata'].get('selected_owner_device_ids')]
    assert validated and all(item['validation_status'] == 'VALIDATED' and item['selection_labels'] for item in validated)
    assert set(calls[0]['owner_device_ids']) == set(validated[0]['selected_owner_device_ids'])


def test_rejected_owner_proposal_is_bound_to_same_selection_before_retry(monkeypatch):
    from backend.nis.engineering.goal_execution.progress import sink
    events, attempts = [], []
    def corrupt_first(candidate, context, payload, prepared):
        selected = context['owner_device_ids_for_this_stage']
        attempts.append(list(selected))
        if len(attempts) == 1:
            candidate['owner_decisions'][selected[0]]['owner_device_id'] = 'foreign-owner'
    instance, prepared, observed = reasoner_with_transport(monkeypatch, owner_mutator=corrupt_first, inventory_mutator=leave_authored_owner_open, derivation_mutator=leave_authored_owner_open)
    token = sink.set(events.append)
    try:
        result = run_reference(instance, prepared)
    finally:
        sink.reset(token)
    calls = [row for row in result['model_calls'] if row.get('owner_device_ids')]
    assert [row['validation_status'] for row in calls[:2]] == ['REJECTED', 'VALIDATED']
    assert calls[0]['owner_device_ids'] == calls[1]['owner_device_ids'] == attempts[0] == attempts[1]
    reports = [event['metadata'] for event in events if (event.get('metadata') or {}).get('source') == 'document_reference_validation' and event['metadata'].get('selected_owner_device_ids')]
    assert [row['validation_status'] for row in reports[:2]] == ['REJECTED', 'VALIDATED']
    assert all(row['selected_owner_device_ids'] == attempts[0] and row['selection_labels'] for row in reports[:2])


def test_bad_sender_port_is_rejected_before_checkpoint_and_same_stage_retried(monkeypatch, tmp_path):
    import json
    import httpx
    from backend.nis.agent.orchestration.local_reasoner import ReferenceReplyCheckpoints
    from backend.nis.infrastructure.storage.saved_storage import ProjectArtifactStore
    from backend.nis.engineering.goal_execution.progress import sink
    from backend.tests.test_reference_reasoner import native_communication_rows, replace_native_communication_rows
    monkeypatch.setenv('SIMULATOR_SAVED_ROOT', str(tmp_path))
    instance, prepared, observed = reasoner_with_transport(monkeypatch)
    checkpoints = ReferenceReplyCheckpoints(ProjectArtifactStore('test-owner-retry'), {'source': 'test-source'})
    saved = []
    real_save = checkpoints.save
    def save(path, body):
        saved.append(body)
        return real_save(path, body)
    checkpoints.save = save
    async def checkpoint_factory(*args):
        return checkpoints
    monkeypatch.setattr(instance, '_source_checkpoints', checkpoint_factory)
    provider = instance.client._transport.handler
    bad_response = []
    def respond(request):
        response = provider(request)
        if not request.url.path.endswith('/show') and not bad_response:
            context = effective_reference_context(json.loads(request.content)['messages'])
            if context['output_fields_for_this_stage'] == ['communication']:
                body = response.json()
                choice = json.loads(body['message']['content'])
                rows = native_communication_rows(choice)
                if rows:
                    row = rows[0]
                    row['source_port_id'] = next(port['id'] for port in context['current_candidate']['ports'] if port['device_id'] != row['producer_device_id'])
                    replace_native_communication_rows(choice, rows)
                    body['message']['content'] = json.dumps(choice)
                    bad_response.append(body)
                    return httpx.Response(200, json=body)
        return response
    monkeypatch.setattr(instance.client._transport, 'handler', respond)
    events = []
    token = sink.set(events.append)
    try:
        result = run_reference(instance, prepared)
    finally:
        sink.reset(token)
    assert len(bad_response) == 1 and bad_response[0] not in saved
    calls = result['model_calls']
    rejected = next(i for i, row in enumerate(calls) if row['stage'] == 'Fachliche Kommunikation' and row['validation_status'] == 'REJECTED')
    assert calls[rejected + 1]['stage'] == calls[rejected]['stage']
    assert calls[rejected + 1]['validation_status'] == 'VALIDATED'
    attempts = [row for row in observed if row['planning_stage'] == 'Fachliche Kommunikation']
    assert attempts[0]['original_source'] == attempts[1]['original_source'] == prepared['source_evidence']['source_text']
    assert attempts[0]['current_candidate']['devices'] == attempts[1]['current_candidate']['devices']
    assert attempts[0]['known_communication'] == attempts[1]['known_communication']
    assert attempts[0]['producer_device_ids_for_this_stage'] == attempts[1]['producer_device_ids_for_this_stage']
    assert result['proposal']['communication'] and result['canonical_writes'] is False
