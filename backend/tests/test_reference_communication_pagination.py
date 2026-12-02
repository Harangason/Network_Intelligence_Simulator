"""Bounded wire framing and unchanged release authority; no native inference."""
from copy import deepcopy
import json

import httpx
import pytest
from jsonschema import Draft202012Validator

from backend.nis.agent.orchestration import local_reasoner as reasoner
from backend.nis.agent.orchestration import project_intake as intake
from backend.nis.engineering.capacity.transmission import profile as release_profile
from backend.tests.test_reference_design import fixture_request, wire
from backend.tests.test_reference_reasoner import (
    complete_design, effective_reference_context, reasoner_with_transport, run_reference,
    native_communication_rows, replace_native_communication_rows,
)


def native_rows(value):
    return native_communication_rows(value)


def rewrite_rows(value, rows, *, complete=None):
    if 'communication_choices' in value:
        assert len(rows) <= 4
    return replace_native_communication_rows(value, rows, complete=complete)


def prepared_and_schema():
    prepared = intake.prepare_reference_design(fixture_request())
    schema = reasoner._reference_schema_for_stage(prepared, {'communication'}, producer_ids=('A',))
    return prepared, schema


def normalized_row(prepared):
    row = next(row for row in complete_design(prepared)['communication'] if row['producer_device_id'] == 'A')
    return intake.ReferenceCommunication.model_validate(row).model_dump(mode='json')


def native_page(schema, rows=(), complete=True):
    value = {field: [] for field in ('devices', 'functions', 'ports', 'measurements', 'commands',
                                    'communication', 'functional_dependencies', 'unresolved')}
    assert len(rows) <= schema['properties']['communication_choices']['maxItems'] == 4
    value.update(communication_choices=deepcopy(list(rows)), communication_complete=complete)
    return value


def test_decoder_rejects_repeated_array_pattern_before_an_unbounded_reply():
    prepared, schema = prepared_and_schema()
    row = normalized_row(prepared)
    # Same structural failure as the real 23-object repetition. Other values
    # are valid fixture values, so rejection must come from bounded framing.
    repeated = [deepcopy({**row, 'id': 'repeated-' + str(index % 3)}) for index in range(23)]
    old_shape = {field: [] for field in ('devices', 'functions', 'ports', 'measurements', 'commands',
                                       'functional_dependencies', 'unresolved')}
    old_shape['communication'] = repeated
    Draft202012Validator.check_schema(schema)
    assert not Draft202012Validator(schema).is_valid(old_shape)
    assert schema['properties']['communication']['maxItems'] == 0
    choices = schema['properties']['communication_choices']
    assert choices['type'] == 'array'
    assert choices['maxItems'] == 4


def test_bounded_array_preserves_authored_id_fields_without_null_slots():
    prepared, schema = prepared_and_schema()
    row = normalized_row(prepared)
    original = deepcopy(row)
    value = native_page(schema, [row])
    assert Draft202012Validator(schema).is_valid(value)
    assert reasoner._reference_expand_communication_page(value) is True
    assert value['communication'] == [original]
    assert 'communication_choices' not in value and 'communication_complete' not in value
    assert intake.reference_design_schema()['properties']['communication']['maxItems'] == 10000


@pytest.mark.parametrize('corruption', ['not_array', 'too_many', 'missing_complete', 'string_complete',
                                        'nonempty_compatibility_array', 'empty_continuation'])
def test_array_decoder_fails_closed_without_erasing_a_malformed_choice(corruption):
    prepared, schema = prepared_and_schema()
    row = normalized_row(prepared)
    value = native_page(schema, [row])
    if corruption == 'not_array': value['communication_choices'] = {'foreign': row}
    elif corruption == 'too_many': value['communication_choices'] = [deepcopy(row) for _ in range(5)]
    elif corruption == 'missing_complete': value.pop('communication_complete')
    elif corruption == 'string_complete': value['communication_complete'] = 'true'
    elif corruption == 'nonempty_compatibility_array': value['communication'] = [row]
    else:
        value['communication_choices'] = []
        value['communication_complete'] = False
    with pytest.raises(ValueError):
        reasoner._reference_expand_communication_page(value)


def test_duplicate_choice_keys_are_rejected_by_the_existing_strict_json_parser():
    with pytest.raises(ValueError, match='Doppelter Schlüssel'):
        intake.document_response_json('{"communication_choices":[],"communication_choices":[]}')


@pytest.mark.parametrize('contract', [
    {'mode': 'CYCLIC', 'period_ms': 10},
    {'mode': 'EVENT', 'minimum_interval_ms': 10, 'trigger': 'on_change'},
    {'mode': 'EVENT', 'minimum_interval_ms': 10, 'trigger': 'explicit', 'release_times_ms': [0, 20]},
    {'mode': 'MIXED', 'period_ms': 50, 'minimum_interval_ms': 10, 'trigger': 'on_change'},
    {'mode': 'ON_REQUEST', 'minimum_interval_ms': 10, 'request_source': 'external_application', 'request_times_ms': [0, 20]},
    {'mode': 'ON_REQUEST', 'minimum_interval_ms': 10, 'request_source': 'bus_message',
     'request_message_ref': 'future-request', 'response_processing_ms': 0},
])
def test_native_mode_schema_and_shared_release_rules_keep_supported_modes(contract):
    prepared, schema = prepared_and_schema()
    row = normalized_row(prepared)
    row.update(transmission_mode=contract['mode'], cycle_ms=contract.get('period_ms'),
               min_interval_ms=contract.get('minimum_interval_ms'), trigger=contract.get('trigger'),
               release_times_ms=contract.get('release_times_ms'), request_source=contract.get('request_source'),
               request_communication_id=contract.get('request_message_ref'),
               response_processing_ms=contract.get('response_processing_ms'), request_times_ms=contract.get('request_times_ms'))
    assert not release_profile(contract, contract.get('period_ms'))['errors']
    assert Draft202012Validator(schema).is_valid(native_page(schema, [row]))
    intake.validate_reference_communication_release(row)


@pytest.mark.parametrize('fault', ['missing_trigger', 'missing_minimum', 'missing_cycle', 'cyclic_trigger', 'missing_request_source'])
def test_missing_scalar_release_decisions_do_not_pass_native_framing_or_shared_admission(fault):
    prepared, schema = prepared_and_schema()
    row = normalized_row(prepared)
    row.update(transmission_mode='EVENT', cycle_ms=None, trigger='on_change', min_interval_ms=10)
    if fault == 'missing_trigger': row['trigger'] = None
    elif fault == 'missing_minimum': row['min_interval_ms'] = None
    elif fault == 'missing_cycle': row.update(transmission_mode='CYCLIC', trigger=None)
    elif fault == 'cyclic_trigger': row.update(transmission_mode='CYCLIC', cycle_ms=10)
    else: row.update(transmission_mode='ON_REQUEST', trigger=None, request_source=None)
    assert not Draft202012Validator(schema).is_valid(native_page(schema, [row]))
    with pytest.raises(ValueError):
        intake.validate_reference_communication_release(row)


def test_explicit_original_schedule_capacity_is_not_shortened_by_native_paging():
    prepared, schema = prepared_and_schema()
    row = normalized_row(prepared)
    times = [index * 10 for index in range(10000)]
    row.update(transmission_mode='EVENT', cycle_ms=None, min_interval_ms=10,
               trigger='explicit', release_times_ms=times)
    value = native_page(schema, [row])
    assert Draft202012Validator(schema).is_valid(value)
    intake.validate_reference_communication_release(row)
    reasoner._reference_expand_communication_page(value)
    assert value['communication'][0]['release_times_ms'] == times


def expanded_design(prepared):
    value = complete_design(prepared)
    for index in range(6):
        value['communication'].append({**deepcopy(value['communication'][2]),
            'id': 'status-' + str(index), 'signal_name': 'status-' + str(index),
            'role': 'STATUS', 'transmission_mode': 'CYCLIC', 'cycle_ms': 50,
            'request_source': None, 'request_communication_id': None, 'response_processing_ms': None,
            'encoding': wire()})
    return value


def test_multiple_native_pages_preserve_all_messages_forward_requests_and_original_source(monkeypatch):
    instance, prepared, observed = reasoner_with_transport(monkeypatch, design_factory=expanded_design)
    result = run_reference(instance, prepared)
    batches = [row for row in observed if row['planning_stage'] == 'Fachliche Kommunikation']
    assert len(batches) >= 3
    assert len(result['proposal']['communication']) == 9
    assert all(row['original_source'] == prepared['source_evidence']['source_text'] for row in batches)
    same_senders = [row for row in batches if row['producer_device_ids_for_this_stage'] == batches[0]['producer_device_ids_for_this_stage']]
    assert len(same_senders) >= 2 and same_senders[1]['known_communication']
    assert same_senders[1]['previous_communication_for_selected_producers']
    assert all(row['current_candidate']['devices'] == same_senders[0]['current_candidate']['devices'] for row in same_senders)
    messages = {row['signal_name']: row for row in result['proposal']['communication']}
    assert messages['response']['request_communication_id'] == messages['request']['id']
    assert result['source_evidence'] == prepared['source_evidence']
    assert result['canonical_writes'] is False and result['approval_required']


@pytest.mark.parametrize('recoverable', [True, False])
def test_invalid_release_is_retried_before_any_following_communication_page(monkeypatch, caplog, recoverable):
    instance, prepared, observed = reasoner_with_transport(monkeypatch)
    provider = instance.client._transport.handler
    rejected = []

    def respond(request):
        response = provider(request)
        if request.url.path.endswith('/show'):
            return response
        context = effective_reference_context(json.loads(request.content)['messages'])
        if context['output_fields_for_this_stage'] != ['communication'] or (recoverable and rejected):
            return response
        body = response.json()
        value = json.loads(body['message']['content'])
        rows = native_rows(value)
        assert rows
        rows[0].update(transmission_mode='EVENT', cycle_ms=None, trigger=None, min_interval_ms=None)
        rewrite_rows(value, rows)
        content = json.dumps(value)
        rejected.append(content)
        return httpx.Response(200, json={**body, 'message': {'content': content}})

    monkeypatch.setattr(instance.client._transport, 'handler', respond)
    if recoverable:
        result = run_reference(instance, prepared)
        assert len(rejected) == 1 and result['status'] == 'REVIEW_REQUIRED'
    else:
        with pytest.raises(ValueError, match='Ereignisverkehr benötigt'):
            run_reference(instance, prepared)
        assert len(rejected) == 2
    first = next(index for index, row in enumerate(observed) if row['planning_stage'] == 'Fachliche Kommunikation')
    assert all(row['planning_stage'] == 'Fachliche Kommunikation' for row in observed[first:])
    assert not any(row.message.startswith('Native reference profile repair requested:') for row in caplog.records)


def test_empty_continuation_exhausts_bounded_retry_without_advancing_or_returning_a_partial_plan(monkeypatch):
    instance, prepared, observed = reasoner_with_transport(monkeypatch)
    provider = instance.client._transport.handler
    attempts = []

    def respond(request):
        response = provider(request)
        if request.url.path.endswith('/show'):
            return response
        context = effective_reference_context(json.loads(request.content)['messages'])
        if context['output_fields_for_this_stage'] != ['communication']:
            return response
        body = response.json()
        value = json.loads(body['message']['content'])
        # A first page may be obliged to produce a primary measurement. Let the
        # authored page through once and keep this sender group open. Test empty
        # progress only after those primary obligations have actually been saved.
        if not context['known_communication']:
            assert native_rows(value)
            value['communication_complete'] = False
            return httpx.Response(200, json={**body, 'message': {'content': json.dumps(value)}})
        assert not value.get('primary_measurement_slots')
        rewrite_rows(value, [], complete=False)
        attempts.append(context)
        return httpx.Response(200, json={**body, 'message': {'content': json.dumps(value)}})

    monkeypatch.setattr(instance.client._transport, 'handler', respond)
    with pytest.raises(ValueError, match='kein Fortschritt'):
        run_reference(instance, prepared)
    assert len(attempts) == 2
    assert attempts[0]['current_candidate'] == attempts[1]['current_candidate']
    assert attempts[0]['known_communication'] == attempts[1]['known_communication']


def test_renaming_an_exact_previous_definition_does_not_advance_a_page(monkeypatch):
    instance, prepared, observed = reasoner_with_transport(monkeypatch)
    provider = instance.client._transport.handler
    attempts = []
    first_definition = []

    def respond(request):
        response = provider(request)
        if request.url.path.endswith('/show'):
            return response
        context = effective_reference_context(json.loads(request.content)['messages'])
        if context['output_fields_for_this_stage'] != ['communication']:
            return response
        body = response.json()
        value = json.loads(body['message']['content'])
        if not attempts:
            row = native_rows(value)[0]
            first_definition.append(deepcopy(row))
        else:
            # Restore the server-injected primary origin for the exact prior
            # private slot. The prompt deliberately omits current communication
            # details; reconstruct only the same deterministic bound identity.
            row = deepcopy(first_definition[0])
            if row['id'].startswith('__primary__'):
                current = context['current_candidate']
                devices = {item['id']: item for item in current['devices']}
                row['value_origin_ref'] = intake.reference_primary_measurement_origin(
                    row['producer_device_id'], devices, current['measurements'], prepared['catalog'],
                    project_id=prepared['project_id'], source_sha256=prepared['source_sha256'],
                    request_sha256=prepared['request_sha256'])
                assert row['value_origin_ref']
            row['id'] = 'renamed-copy-' + str(len(attempts))
        rewrite_rows(value, [row], complete=False)
        attempts.append(context)
        return httpx.Response(200, json={**body, 'message': {'content': json.dumps(value)}})

    monkeypatch.setattr(instance.client._transport, 'handler', respond)
    with pytest.raises(ValueError, match='dieselbe vollständige Definition'):
        run_reference(instance, prepared)
    assert len(attempts) == 3  # One accepted page, then the bounded two retries.
    assert len(attempts[1]['known_communication']) == 1
    assert attempts[1]['current_candidate'] == attempts[2]['current_candidate']
    assert attempts[1]['known_communication'] == attempts[2]['known_communication']


def test_distinct_parallel_definitions_are_not_similarity_deduplicated(monkeypatch):
    def parallel(prepared):
        value = complete_design(prepared)
        row = deepcopy(value['communication'][0])
        # A separately named extra feedback value is only a review proposal;
        # identical encoding does not establish a second physical measurement.
        row.update(id='parallel-source-purpose', signal_name='unproven-parallel-feedback',
                   role='FEEDBACK', value_origin_ref=None,
                   rationale='Separately authored proposed feedback requiring origin review.')
        value['communication'].append(row)
        return value

    instance, prepared, observed = reasoner_with_transport(monkeypatch, design_factory=parallel)
    result = run_reference(instance, prepared)
    assert len(result['proposal']['communication']) == 4
    assert any(row['rationale'].startswith('Separately authored') for row in result['proposal']['communication'])
    rows = result['proposal']['communication']
    primary = [row for row in rows if row['role'] == 'MEASUREMENT']
    extra = [row for row in rows if row['signal_name'] == 'unproven-parallel-feedback']
    request = [row for row in rows if row['signal_name'] == 'request' and row['role'] == 'FEEDBACK']
    assert len(primary) == len(extra) == len(request) == 1
    assert primary[0]['id'] != extra[0]['id'] and primary[0]['encoding'] == extra[0]['encoding']
    assert extra[0]['role'] == 'FEEDBACK' and extra[0]['value_origin_ref'] is None
    assert request[0]['value_origin_ref'] is None
    assert result['status'] == 'REVIEW_REQUIRED' and result['canonical_writes'] is False
    assert result['source_evidence'] == prepared['source_evidence']
    assert len(result['proposal']['unresolved']) == 2
    assert {(item['code'], item['target_ref']) for item in result['proposal']['unresolved']} == {
        ('REFERENCE_VALUE_ORIGIN_UNKNOWN', request[0]['id']),
        ('REFERENCE_VALUE_ORIGIN_UNKNOWN', extra[0]['id'])}
