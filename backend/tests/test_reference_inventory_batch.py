"""Bounded native inventory wire, never generated original-model evidence."""
from copy import deepcopy

import pytest
from jsonschema import Draft202012Validator, ValidationError

from backend.nis.agent.orchestration import local_reasoner as r
from backend.nis.agent.orchestration import project_intake as intake
from backend.tests.test_reference_design import fixture_request, fixture_design
from backend.tests.test_reference_reasoner import only_authored_feedback_requires_review


def batch_case(count=3):
    prepared = intake.prepare_reference_design(fixture_request())
    sensor = next(row for row in intake.ReferenceDesignProposal.model_validate(
        fixture_design(prepared)).model_dump(mode='json')['devices'] if row['kind'] == 'SENSOR')
    fact = sensor['source_fact_ids'][0]
    prepared['facts'][fact].update(kind='INSTANCE', quantity=count)
    names = [f'Independent probe {i}' for i in range(count)]
    target = dict(fact_id=fact, member=None, names=names, minimum_rows=count, max_rows=count)
    schema = r._reference_schema_for_stage(prepared, {'devices'}, inventory_target=target)
    wire = schema['properties']['inventory_choices']
    choices = {}
    for index, name in enumerate(names):
        slot = wire.get('properties', {}).get(name, wire.get('items'))
        variants = slot.get('anyOf', [slot])
        variant = next(row for row in variants if row['properties']['choice_kind']['enum'] == ['NEW_SENSOR'])
        choices[name] = {**deepcopy(sensor), 'choice_kind': 'NEW_SENSOR', 'name': name,
                         'id': variant['properties']['id']['enum'][0]}
    value = {'devices': [], 'unresolved': [], 'inventory_complete': True, 'inventory_choices': choices}
    return prepared, target, schema, value


def test_named_batch_grammar_and_runtime_preserve_all_distinct_identities():
    prepared, target, schema, value = batch_case(8)
    Draft202012Validator(schema).validate(value)
    choices = value['inventory_choices']
    assert len({row['id'] for row in choices.values()}) == 8
    expanded = r._reference_expand_inventory_choices([], choices, inventory_target=target)
    delta = r._reference_scoped_inventory_delta([], expanded, inventory_target=target)
    merged = r._reference_merge_inventory_devices([], delta, target, prepared['facts'])
    assert [row['name'] for row in merged] == target['names']
    assert all(row['quantity'] == 1 and row['source_fact_ids'] == [target['fact_id']] for row in merged)
    assert r._reference_inventory_progress([], merged)


@pytest.mark.parametrize('fault', ['missing', 'foreign_slot', 'wrong_name', 'wrong_kind', 'foreign_source', 'duplicate_id'])
def test_batch_schema_rejects_missing_foreign_or_colliding_choices(fault):
    _, target, schema, value = batch_case()
    assert schema['properties']['inventory_choices']['type'] == 'object'
    choices = value['inventory_choices']; a, b, _ = target['names']
    if fault == 'missing': choices.pop(a)
    elif fault == 'foreign_slot': choices['foreign'] = choices.pop(a)
    elif fault == 'wrong_name': choices[a]['name'] = b
    elif fault == 'wrong_kind': choices[a]['kind'] = 'ACTUATOR'
    elif fault == 'foreign_source': choices[a]['source_fact_ids'] = ['foreign']
    elif fault == 'duplicate_id': choices[a]['id'] = choices[b]['id']
    with pytest.raises(ValidationError): Draft202012Validator(schema).validate(value)


def test_runtime_rejects_missing_or_misbound_batch_even_without_schema():
    _, target, _, value = batch_case()
    choices = value['inventory_choices']
    # Establish support first so these negatives cannot pass on an old list-only decoder.
    assert len(r._reference_expand_inventory_choices([], choices, inventory_target=target)) == 3
    for changed in ({}, {**choices, 'foreign': choices[target['names'][0]]}):
        with pytest.raises(ValueError):
            r._reference_expand_inventory_choices([], changed, inventory_target=target)
    changed = deepcopy(choices)
    changed[target['names'][0]]['name'] = target['names'][1]
    with pytest.raises(ValueError):
        r._reference_expand_inventory_choices([], changed, inventory_target=target)


def test_batch_target_cannot_bypass_shared_eight_identity_bound():
    with pytest.raises(ValueError): batch_case(9)


def test_normal_planner_batches_seventeen_confirmed_sensor_names_without_scope_loss(monkeypatch):
    import json
    from backend.tests.test_reference_reasoner import reasoner_with_transport, run_reference, complete_design
    request = fixture_request(sensor_group='17 Sensoren')
    source, raw = request['prompt'].split('\n- Dokument-Geräte: ', 1)
    envelope = json.loads(raw)
    fact = next(row for row in envelope['facts'] if row['role'] == 'SENSOR')
    fact.update(kind='INSTANCE', quantity=17)
    envelope['devices'].append({**fact, 'minimum': False})
    request['prompt'] = source + '\n- Dokument-Geräte: ' + json.dumps(envelope, ensure_ascii=False)
    # This case checks preservation of existing identities. Explicitly bind a
    # named member; an unconfirmed quantity alone is tested separately above.
    request['prompt'] += '\n- Sensor-Messgrößen: {"17 Sensoren1":"temperature"}'

    def authored_design(prepared):
        design = complete_design(prepared)
        first = next(row for row in design['devices'] if row['kind'] == 'SENSOR')
        names = [row['name'] for row in prepared['catalog']['source_devices']
                 if row['evidence']['source_quote'] == '17 Sensoren']
        assert len(names) == 17
        first['name'] = names[0]
        port = next(row for row in design['ports'] if row['device_id'] == first['id'])
        measurement = next(row for row in design['measurements'] if row['device_id'] == first['id'])
        communication = next(row for row in design['communication'] if row['producer_device_id'] == first['id'])
        for index, name in enumerate(names[1:], 1):
            identity, port_id = f'authored-sensor-{index}', f'authored-port-{index}'
            design['devices'].append({**deepcopy(first), 'id': identity, 'name': name})
            design['ports'].append({**deepcopy(port), 'id': port_id, 'device_id': identity})
            design['measurements'].append({**deepcopy(measurement), 'device_id': identity})
            design['communication'].append({**deepcopy(communication), 'id': f'authored-signal-{index}',
                'signal_name': f'authored-signal-{index}', 'producer_device_id': identity, 'source_port_id': port_id})
        return design

    engine, prepared, observed = reasoner_with_transport(monkeypatch, request=request, design_factory=authored_design)
    from backend.nis.engineering.goal_execution.progress import sink
    events = []
    token = sink.set(events.append)
    try:
        result = run_reference(engine, prepared)
    finally:
        sink.reset(token)
    targets = [row['inventory_target_for_this_stage'] for row in observed
               if row.get('inventory_target_for_this_stage') and
               prepared['facts'][row['inventory_target_for_this_stage']['fact_id']]['role'] == 'SENSOR']
    assert [len(target['names']) for target in targets] == [8, 8, 1]
    assert len({row['id'] for row in result['proposal']['devices']}) == 19
    assert {row['name'] for row in result['proposal']['devices'] if row['kind'] == 'SENSOR'} == {
        f'17 Sensoren{i}' for i in range(1, 18)
    }
    assert len(result['proposal']['measurements']) == 17
    assert result['source_evidence'] == prepared['source_evidence']
    assert only_authored_feedback_requires_review(result, expected_request_count=1)
    outputs = [event for event in events if event.get('metadata', {}).get('source') == 'document_reference_output'
               and (event['metadata'].get('inventory_target') or {}).get('fact_id') == targets[0]['fact_id']]
    assert outputs
    assert {event['metadata']['selected_inventory_bound_count'] for event in outputs} == {0, 8, 16}
    for event in outputs:
        meta = event['metadata']
        assert meta['selected_inventory_required_count'] == 17
        assert meta['selected_inventory_batch_size'] == len(meta['inventory_target']['names'])
        assert f"{meta['selected_inventory_bound_count']} von 17" in event['text']
        assert 'kein freigegebenes Modell' in event['text']


@pytest.mark.parametrize('label,role', [('Sensortypen', 'SENSOR'), ('Sensor types', 'SENSOR'),
                                       ('Aktortypen', 'ACTUATOR'), ('Actuator types', 'ACTUATOR')])
def test_explicit_type_list_role_matches_member_contract(label, role):
    text = label + ' (Links, Rechts)'
    assert intake.document_component_policy(text) == {'kind': 'CATEGORY', 'role': role, 'quantity': None}
    assert intake.reference_inventory_members({'kind': 'CATEGORY', 'role': role, 'source_quote': text}) == ['Links', 'Rechts']


@pytest.mark.parametrize('text,kind', [('Sensortypen müssen geprüft werden.', 'REQUIREMENT'),
                                     ('Das System verarbeitet Sensortypen (Links, Rechts).', 'FUNCTION'),
                                     ('Unbekannte Typen (Links, Rechts)', None)])
def test_mentions_and_requirements_are_not_promoted_to_type_list_hardware(text, kind):
    policy = intake.document_component_policy(text)
    assert (policy['kind'] if policy else None) == kind
    if policy: assert policy['role'] == 'OTHER'


def quantity_name_case():
    prepared = intake.prepare_reference_design(fixture_request(controller_count=3))
    fact_id = next(key for key, fact in prepared['facts'].items() if fact['role'] == 'CONTROLLER')
    slots = [row['name'] for row in prepared['catalog']['source_devices']]
    target = dict(fact_id=fact_id, member=None, names=slots, minimum_rows=3,
                  max_rows=3, proposed_names=True)
    schema = r._reference_schema_for_stage(prepared, {'devices'}, inventory_target=target)
    choices = {}
    for slot, name in zip(slots, ['Motorsteuerung', 'Batteriemanagement', 'Klimasteuerung']):
        variant = schema['properties']['inventory_choices']['properties'][slot]
        variant = next(row for row in variant.get('anyOf', [variant])
                       if row['properties']['choice_kind']['enum'] == ['NEW_CONTROLLER'])
        assert 'enum' not in variant['properties']['name']
        choices[slot] = {'choice_kind': 'NEW_CONTROLLER', **intake.ReferenceDevice(
            id=variant['properties']['id']['enum'][0], name=name, kind='CONTROLLER', quantity=1,
            source_fact_ids=[fact_id], purpose=name,
            rationale='Benannte virtuelle Referenzannahme zur ausdrücklich deklarierten Quellmenge.'
        ).model_dump(mode='json')}
    return prepared, target, schema, {'devices': [], 'unresolved': [], 'inventory_complete': True,
                                    'inventory_choices': choices}


def test_proposed_quantity_slot_labels_cannot_be_used_as_device_names():
    _, target, _, value = quantity_name_case()
    slot, decision = next(iter(value['inventory_choices'].items()))
    decision['name'] = slot.upper() + ' '
    with pytest.raises(ValueError, match='Mengenplätze sind keine Gerätenamen'):
        r._reference_expand_inventory_choices([], value['inventory_choices'], inventory_target=target)


def test_unlabelled_slots_disambiguate_names_without_changing_device_choices():
    _, target, _, value = quantity_name_case()
    choices = value['inventory_choices']
    first, second, third = choices.values()
    first['name'] = 'Motorsteuerung'
    second['name'] = 'Motorsteuerung (2)'
    third['name'] = 'Motorsteuerung'
    existing = [dict(id='existing', name='MOTORSTEUERUNG')]
    options = {'inventory_target': target, 'reserved_names': ('Motorsteuerung (3)',)}

    devices = r._reference_expand_inventory_choices(existing, choices, **options)

    assert [row['name'] for row in devices] == ['Motorsteuerung (4)', 'Motorsteuerung (2)', 'Motorsteuerung (5)']
    assert [row['id'] for row in devices] == [row['id'] for row in choices.values()]
    assert [row['purpose'] for row in devices] == [row['purpose'] for row in choices.values()]
    assert existing == [dict(id='existing', name='MOTORSTEUERUNG')]
    assert first['name'] == third['name'] == 'Motorsteuerung'
    assert r._reference_expand_inventory_choices(existing, choices, **options) == devices


def test_quantity_slots_keep_bound_identities_but_offer_explicit_reviewed_names():
    prepared, target, schema, value = quantity_name_case()
    Draft202012Validator(schema).validate(value)
    compact, codec = r._reference_compact_inventory_schema(schema)
    wire = deepcopy(value)
    for slot, choice in wire['inventory_choices'].items():
        record = codec[slot][choice['choice_kind']]
        assert 'name' not in record['constants'] and 'name' in record['required']
        wire['inventory_choices'][slot] = {key: field for key, field in choice.items() if key in record['allowed']}
    Draft202012Validator(compact).validate(wire)
    devices = r._reference_expand_inventory_choices([], wire['inventory_choices'],
        inventory_target=target, inventory_codec=codec)
    merged = r._reference_merge_inventory_devices([], devices, target, prepared['facts'])
    assert [row['name'] for row in merged] == ['Motorsteuerung', 'Batteriemanagement', 'Klimasteuerung']
    assert len({row['id'] for row in merged}) == 3
    assert all(row['source_fact_ids'] == [target['fact_id']] and row['quantity'] == 1 for row in merged)
    findings = intake._validate_reference_inventory({'devices': merged}, prepared, [], partial=True)
    assert not any(row['target_ref'] == target['fact_id'] for row in findings)
    closure = {**target, 'names': [], 'minimum_rows': 0, 'max_rows': 1}
    assert r._reference_inventory_closed(prepared, closure, merged)
    assert r._reference_merge_inventory_devices(merged, [], closure, prepared['facts']) == merged
    assert not r._reference_inventory_progress(merged, merged)
    assert prepared['facts'][target['fact_id']]['quantity'] == 3
    review = intake.validate_reference_design({'devices': merged}, prepared)
    name_evidence = [row for row in review['decision_evidence'] if row['field'] == 'name']
    assert {row['target_ref'] for row in name_evidence} == {row['id'] for row in merged}
    assert all(row['kind'] == 'REFERENCE_ASSUMPTION' and row['source_fact_ids'] == [target['fact_id']]
               and row['reference_sources'] == [] for row in name_evidence)
    assert review['canonical_writes'] is False and review['approval_required'] is True
    assert review['source_evidence'] == prepared['source_evidence']
    invalid = deepcopy(merged); invalid[0]['name'] = ' '
    assert not r._reference_inventory_closed(prepared, closure, invalid)


@pytest.mark.parametrize('fault', ['missing_name', 'wrong_id', 'wrong_role', 'wrong_source', 'long_name'])
def test_quantity_naming_does_not_release_other_native_constraints(fault):
    _, _, schema, value = quantity_name_case()
    choice = next(iter(value['inventory_choices'].values()))
    if fault == 'missing_name': choice.pop('name')
    elif fault == 'wrong_id': choice['id'] = 'foreign'
    elif fault == 'wrong_role': choice['kind'] = 'GATEWAY'
    elif fault == 'wrong_source': choice['source_fact_ids'] = ['foreign']
    elif fault == 'long_name': choice['name'] = 'x' * 121
    with pytest.raises(ValidationError): Draft202012Validator(schema).validate(value)


@pytest.mark.parametrize('fault', ['duplicate_name', 'missing', 'extra', 'wrong_source', 'wrong_role'])
def test_quantity_naming_still_requires_exact_unique_scoped_inventory(fault):
    prepared, target, _, value = quantity_name_case()
    devices = [deepcopy(row) for row in value['inventory_choices'].values()]
    for row in devices: row.pop('choice_kind')
    if fault == 'duplicate_name': devices[1]['name'] = devices[0]['name']
    elif fault == 'missing': devices.pop()
    elif fault == 'extra': devices.append({**devices[0], 'id': 'extra', 'name': 'Extra'})
    elif fault == 'wrong_source': devices[0]['source_fact_ids'] = ['foreign']
    elif fault == 'wrong_role': devices[0]['kind'] = 'GATEWAY'
    if fault == 'missing':
        findings = intake._validate_reference_inventory({'devices': devices}, prepared, [], partial=True)
        assert any(row['target_ref'] == target['fact_id'] for row in findings)
    else:
        with pytest.raises(ValueError): intake._validate_reference_inventory({'devices': devices}, prepared, [], partial=True)


def test_literal_multi_instance_names_remain_immutable_and_cannot_enable_proposed_names():
    request = fixture_request(controller_count=3, controller_names=['Controller1', 'Controller2', 'Controller3'])
    prepared = intake.prepare_reference_design(request)
    devices, _ = r._reference_declared_instances(prepared, prepared['facts'])
    assert {row['name'] for row in devices} == {'Controller1', 'Controller2', 'Controller3'}
    fact_id = devices[0]['source_fact_ids'][0]
    intake._validate_reference_inventory({'devices': devices}, prepared, [], partial=True)
    review = intake.validate_reference_design({'devices': devices}, prepared)
    assert not any(row['field'] == 'name' for row in review['decision_evidence'])
    target = dict(fact_id=fact_id, member=None, names=[row['name'] for row in devices],
                  minimum_rows=3, max_rows=3, proposed_names=True)
    with pytest.raises(ValueError, match='Mengenplätze'):
        r._reference_schema_for_stage(prepared, {'devices'}, inventory_target=target)
    devices[0]['name'] = 'UnconfirmedReplacement'
    with pytest.raises(ValueError, match='Instanzidentität'):
        intake._validate_reference_inventory({'devices': devices}, prepared, [], partial=True)


def test_confirmed_quantity_slot_name_is_not_released_for_renaming():
    prepared, target, _, _ = quantity_name_case()
    prepared['catalog']['confirmed_connections'][target['names'][0]] = 'can_fd'
    assert intake.reference_inventory_source_names(prepared, target['fact_id']) == target['names']
    with pytest.raises(ValueError, match='Mengenplätze'):
        r._reference_schema_for_stage(prepared, {'devices'}, inventory_target=target)


@pytest.mark.parametrize('fault', ['foreign_slot', 'source_context', 'singleton', 'member'])
def test_quantity_name_target_cannot_escape_original_catalog_scope(fault):
    prepared, target, _, _ = quantity_name_case()
    if fault == 'foreign_slot': target['names'][0] = 'Foreign scope'
    elif fault == 'source_context':
        for row in prepared['catalog']['source_devices']:
            row['evidence']['source_context'] = ['Other system']
    elif fault == 'singleton': prepared['facts'][target['fact_id']]['quantity'] = 1
    elif fault == 'member': target['member'] = 'Unsupported type binding'
    with pytest.raises(ValueError, match='Mengenplätze'):
        r._reference_schema_for_stage(prepared, {'devices'}, inventory_target=target)


@pytest.mark.parametrize('lowercase_host', [False, True])
def test_reviewed_manual_function_host_keeps_its_quantity_slot_identity(lowercase_host):
    base = intake.prepare_reference_design(fixture_request(controller_count=3))
    fact_id = next(key for key, fact in base['facts'].items() if fact['role'] == 'CONTROLLER')
    function_id = next(key for key, fact in base['facts'].items() if fact['kind'] == 'FUNCTION')
    slots = [row['name'] for row in base['catalog']['source_devices']]
    selected = slots[0].lower() if lowercase_host else slots[0]
    request = fixture_request(controller_count=3,
        assignments={base['fact_id_map'][function_id]: selected})
    prepared = intake.prepare_reference_design(request)
    assert prepared['source_evidence']['function_assignments'][prepared['fact_id_map'][function_id]] == selected
    assert intake.reference_inventory_source_names(prepared, fact_id) == slots
    target = dict(fact_id=fact_id, member=None, names=slots, minimum_rows=3,
                  max_rows=3, proposed_names=True)
    with pytest.raises(ValueError, match='Mengenplätze'):
        r._reference_schema_for_stage(prepared, {'devices'}, inventory_target=target)
    devices, _ = r._reference_declared_instances(prepared, prepared['facts'])
    assert {row['name'] for row in devices} == set(slots)
    choice = intake.reference_function_host_choices(prepared, devices, function_id)
    assert choice['confirmed'] is True
    assert choice['executor_ids'] == [next(row['id'] for row in devices if row['name'] == slots[0])]
    intake._validate_reference_inventory({'devices': devices}, prepared, [], partial=True)
    devices[0]['name'] = 'Replacement loses the reviewed function binding'
    with pytest.raises(ValueError, match='Instanzidentität'):
        intake._validate_reference_inventory({'devices': devices}, prepared, [], partial=True)
