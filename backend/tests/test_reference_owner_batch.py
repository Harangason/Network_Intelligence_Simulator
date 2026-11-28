"""Private batching/codec contracts, not native original acceptance."""
from copy import deepcopy
import hashlib
import json

import pytest
from jsonschema import Draft202012Validator

from backend.nis.agent.orchestration import local_reasoner as reasoner
from backend.nis.agent.orchestration import project_intake as intake
from backend.tests.test_reference_inventory_batch import batch_case


@pytest.mark.parametrize('compact', [False, True])
def test_batched_sensor_owner_ids_survive_the_actual_compact_codec(compact):
    prepared, target, _, value = batch_case()
    known, _ = reasoner._reference_declared_instances(prepared, prepared['facts'])
    assert len(known) == 1 and known[0]['kind'] == 'CONTROLLER'
    schema = reasoner._reference_schema_for_stage(
        prepared, {'devices'}, inventory_target=target, existing_devices=known)
    for slot, row in value['inventory_choices'].items():
        variants = schema['properties']['inventory_choices']['properties'][slot]['anyOf']
        variant = next(item for item in variants
                       if item['properties']['owner_device_id']['type'] == 'string')
        row.update(id=variant['properties']['id']['enum'][0], owner_device_id=known[0]['id'])
    codec = {}
    if compact:
        schema, codec = reasoner._reference_compact_inventory_schema(schema)
        for slot, row in value['inventory_choices'].items():
            allowed = codec[slot][row['choice_kind']]['allowed']
            assert 'owner_device_id' in allowed
            value['inventory_choices'][slot] = {key: field for key, field in row.items() if key in allowed}
    validator = Draft202012Validator(schema)
    validator.validate(value)
    expanded = reasoner._reference_expand_inventory_choices(
        known, value['inventory_choices'], inventory_target=target, inventory_codec=codec)
    assert len(expanded) == 3 and {row['owner_device_id'] for row in expanded} == {known[0]['id']}
    intake._validate_reference_inventory({'devices': [*known, *expanded]}, prepared, [], partial=True)
    wrong = deepcopy(value)
    next(iter(wrong['inventory_choices'].values()))['owner_device_id'] = known[0]['name']
    assert not validator.is_valid(wrong)


def test_mixed_role_batch_keeps_same_reply_host_and_strict_runtime_identity():
    # The original reviewed source, not a mutation of prepared facts, grants
    # this generic physical category. Public validation reparses that source.
    source = 'Fertigungszellen'
    envelope = {'source_text': source, 'source_name': 'unit-cells.txt',
                'source_sha256': hashlib.sha256(source.encode()).hexdigest(),
                'source_chars': len(source), 'devices': [], 'questions': [],
                'facts': [{'name': source, 'kind': 'CATEGORY', 'role': 'OTHER',
                           'quantity': None, 'source_quote': source, 'source_context': []}],
                'technologies': [], 'answers': [], 'function_assignments': {}}
    prepared = intake.prepare_reference_design({'mode': 'EXAMPLE_PROJECT',
        'prompt': source + '\n- Dokument-Geräte: ' + json.dumps(envelope, ensure_ascii=False)})
    fact_id = next(iter(prepared['facts']))
    target = {'fact_id': fact_id, 'member': None,
              'names': ['Unit cell controller', 'Unit cell sensor', 'Unit cell actuator'],
              'minimum_rows': 3, 'max_rows': 3}
    value = {'devices': [], 'unresolved': [], 'inventory_complete': True, 'inventory_choices': {}}
    schema = reasoner._reference_schema_for_stage(prepared, {'devices'}, inventory_target=target)
    controller_id = None
    for slot, kind in zip(target['names'], ['CONTROLLER', 'SENSOR', 'ACTUATOR'], strict=True):
        variants = schema['properties']['inventory_choices']['properties'][slot]['anyOf']
        variant = next(row for row in variants
                       if row['properties']['choice_kind']['enum'] == ['NEW_' + kind]
                       and row['properties']['owner_device_id']['type'] == ('null' if kind == 'CONTROLLER' else 'string'))
        identity = variant['properties']['id']['enum'][0]
        value['inventory_choices'][slot] = {'choice_kind': 'NEW_' + kind,
            **intake.ReferenceDevice(id=identity, name=slot, kind=kind, quantity=1,
                source_fact_ids=[fact_id], owner_device_id=controller_id,
                rationale='Unit category realization, no actual model output.').model_dump(mode='json')}
        if kind == 'CONTROLLER':
            controller_id = identity
    Draft202012Validator(schema).validate(value)
    expanded = reasoner._reference_expand_inventory_choices([], value['inventory_choices'], inventory_target=target)
    intake._validate_reference_inventory({'devices': expanded}, prepared, [], partial=True)
    wrong = deepcopy(expanded)
    wrong[1]['owner_device_id'] = wrong[0]['name']
    with pytest.raises(ValueError, match='Controller im selben Profil'):
        intake._validate_reference_inventory({'devices': wrong}, prepared, [], partial=True)
