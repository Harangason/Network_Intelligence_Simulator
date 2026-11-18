"""Reject unusable native function hosts before any downstream IO decisions."""
from copy import deepcopy
import hashlib
import json

import pytest
from jsonschema import Draft202012Validator

from backend.nis.agent.orchestration import local_reasoner as r
from backend.nis.agent.orchestration import project_intake as i
from backend.tests.test_reference_design import fixture_request, fixture_design
from backend.tests.test_reference_reasoner import effective_reference_context


def authored():
    request = fixture_request()
    _, envelope = request['prompt'].split('\n- Dokument-Geräte: ')
    evidence = json.loads(envelope)
    name = 'Gateway Gate1'
    quote = '1 Gateway Gate1'
    source = evidence['source_text'] + '\n' + quote
    gateway_fact = {'name': name, 'kind': 'INSTANCE', 'role': 'GATEWAY', 'quantity': 1,
                    'source_quote': quote, 'source_context': []}
    evidence.update(source_text=source, source_chars=len(source),
                    source_sha256=hashlib.sha256(source.encode()).hexdigest())
    evidence['facts'].append(gateway_fact)
    evidence['devices'].append({key: value for key, value in {**gateway_fact, 'minimum': False}.items() if key != 'kind'})
    request['prompt'] = source + '\n- Dokument-Geräte: ' + json.dumps(evidence)
    prepared = i.prepare_reference_design(request)
    candidate = i.ReferenceDesignProposal.model_validate(fixture_design(prepared)).model_dump(mode='json')
    controller = candidate['devices'][0]
    gateway_id = next(key for key, fact in prepared['facts'].items() if fact['name'] == name)
    gateway_name = next(row['name'] for row in prepared['catalog']['source_devices']
                        if row.get('evidence', {}).get('source_quote') == quote)
    candidate['devices'].append({**deepcopy(controller), 'id': 'G', 'name': gateway_name, 'kind': 'GATEWAY',
                                 'source_fact_ids': [gateway_id]})
    ids = tuple(row['source_fact_id'] for row in candidate['functions'])
    return prepared, candidate, ids


@pytest.mark.parametrize('owner', ['A', 'S', 'unknown'])
def test_invalid_physical_executor_is_rejected_at_function_boundary(owner):
    prepared, candidate, _ = authored()
    function = deepcopy(candidate['functions'][0])
    function['executor_device_ids'] = [owner]
    with pytest.raises(ValueError, match='Controller'):
        i.validate_reference_function_hosts([function], candidate['devices'], prepared)


def test_invalid_prior_function_cannot_feed_the_existing_port_context():
    prepared, candidate, _ = authored()
    candidate['functions'][0]['executor_device_ids'] = ['A']
    with pytest.raises(ValueError, match='Controller'):
        r._reference_port_function_context(candidate['devices'], candidate['functions'], prepared['facts'], ['C'])


@pytest.mark.parametrize('owner', ['C', 'G'])
def test_controller_and_gateway_are_valid_executors_without_mutating_source(owner):
    prepared, candidate, _ = authored()
    function = deepcopy(candidate['functions'][0])
    function['executor_device_ids'] = [owner]
    before = deepcopy((prepared, candidate, function))
    i.validate_reference_function_hosts([function], candidate['devices'], prepared)
    assert (prepared, candidate, function) == before


def test_native_function_schema_rejects_actor_and_unknown_ids_but_accepts_gateway():
    prepared, candidate, ids = authored()
    schema = r._reference_schema_for_stage(prepared, {'functions', 'functional_dependencies'},
        function_ids=ids[:1], existing_devices=candidate['devices'])
    function = {key: value for key, value in candidate['functions'][0].items() if key != 'source_fact_id'}
    def output(owner):
        return {**i.ReferenceDesignProposal().model_dump(mode='json'),
                'functions_by_fact': {ids[0]: {**function, 'executor_device_ids': [owner]}}}
    validator = Draft202012Validator(schema)
    assert validator.is_valid(output('G'))
    assert validator.is_valid(output('C'))
    assert not validator.is_valid(output('A'))
    assert not validator.is_valid(output('S'))
    assert not validator.is_valid(output('unknown'))


def test_confirmed_host_is_bound_in_stage_and_schema_not_only_at_final_review():
    prepared, candidate, ids = authored()
    prepared['source_evidence']['function_assignments'][prepared['fact_id_map'][ids[0]]] = candidate['devices'][-1]['name']
    function = deepcopy(candidate['functions'][0])
    with pytest.raises(ValueError, match='bestätigter Funktionsausführer'):
        i.validate_reference_function_hosts([function], candidate['devices'], prepared)
    function['executor_device_ids'] = ['G']
    i.validate_reference_function_hosts([function], candidate['devices'], prepared)
    choices = i.reference_function_host_choices(prepared, candidate['devices'], ids[0])
    assert choices['executor_ids'] == ['G'] and choices['confirmed'] is True


def test_cross_profile_executor_is_rejected_by_same_source_scope_policy():
    prepared, candidate, ids = authored()
    foreign_fact = 'foreign-source'
    prepared['facts'][foreign_fact] = {**deepcopy(prepared['facts'][ids[0]]),
                                      'kind': 'INSTANCE', 'source_context': ['System 2: Foreign']}
    candidate['devices'][0]['source_fact_ids'] = [foreign_fact]
    function = candidate['functions'][0]
    with pytest.raises(ValueError, match='Profilgrenze'):
        i.validate_reference_function_hosts([function], candidate['devices'], prepared)


def test_candidate_projection_does_not_present_choices_as_confirmed_assignments():
    prepared, candidate, ids = authored()
    view = r._reference_function_stage_context(prepared, candidate['devices'], ids[:1])['functions'][ids[0]]
    assert view['assignment_status'] == 'DECISION_REQUIRED'
    assert view['confirmed_executor_device_ids'] is None
    assert set(view['eligible_executor_device_ids']) == {'C', 'G'}
    assert 'executor_ids' not in view
    prepared['source_evidence']['function_assignments'][prepared['fact_id_map'][ids[0]]] = candidate['devices'][-1]['name']
    view = r._reference_function_stage_context(prepared, candidate['devices'], ids[:1])['functions'][ids[0]]
    assert view['assignment_status'] == 'CONFIRMED'
    assert view['confirmed_executor_device_ids'] == ['G']


@pytest.mark.parametrize('transition', ['fresh', 'append', 'rebase'])
def test_selected_function_sources_and_eligible_hosts_are_literal_and_complete(transition):
    prepared, candidate, ids = authored()
    context = {'planning_stage': 'Atomare und zusammengesetzte Funktionen',
        'original_source': prepared['source_evidence']['source_text'], 'original_facts': prepared['facts'],
        'current_candidate': candidate, 'function_fact_ids_for_this_stage': list(ids[:1]),
        'selected_function_context': r._reference_function_stage_context(
            prepared, candidate['devices'], ids[:1]),
        'output_fields_for_this_stage': ['functions', 'functional_dependencies']}
    before = deepcopy(context)
    earlier = {**deepcopy(context), 'planning_stage': 'Earlier inventory'}
    initial, _, _ = r._reference_context_messages([], None, earlier, 'Authored', 131072)
    history = [*initial, {'role': 'assistant', 'content': '{"old_inventory":true}'}] if transition != 'fresh' else []
    if transition == 'rebase':
        history.append({'role': 'user', 'content': 'overflow' * 20000})
    messages, _, _ = r._reference_context_messages(history, earlier if history else None,
        context, 'Authored', 131072)
    selection = json.loads(messages[-1]['content'])['nis_current_selection']['selected_function_context']
    assert selection == context['selected_function_context']
    assert selection['functions'][ids[0]]['source_fact'] == prepared['facts'][ids[0]]
    assert {row['id'] for row in selection['eligible_executors']} == {'C', 'G'}
    assert all(row['kind'] in {'CONTROLLER', 'GATEWAY'} for row in selection['eligible_executors'])
    assert effective_reference_context(messages) == context
    assert context == before
