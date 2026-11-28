"""Native decoder identity regressions; no model or production acceptance."""
from copy import deepcopy

import pytest
from jsonschema import Draft202012Validator

from backend.nis.agent.orchestration import project_intake as intake
from backend.nis.agent.orchestration.local_reasoner import (
    _reference_declared_instances, _reference_schema_for_stage,
)
from backend.tests.test_reference_design import fixture_request


def owner_case(*, derived=False, hosts=True):
    prepared = intake.prepare_reference_design(fixture_request())
    known, _ = _reference_declared_instances(prepared, prepared['facts'])
    for fact in prepared['facts'].values():
        fact['source_context'] = ['System A']
    controller = known[0]
    controller['name'] = 'Motorsteuergerät'
    selected = next(key for key, row in prepared['facts'].items()
                    if row['kind'] == ('FUNCTION' if derived else 'CATEGORY')
                    and (derived or row['role'] == 'SENSOR'))
    foreign_fact = deepcopy(prepared['facts'][controller['source_fact_ids'][0]])
    foreign_fact['source_context'] = ['System B']
    prepared['facts']['foreign-fact'] = foreign_fact
    foreign = {**deepcopy(controller), 'id': 'foreign-controller',
               'source_fact_ids': ['foreign-fact']}
    non_host = {**deepcopy(controller), 'id': 'another-sensor', 'kind': 'SENSOR'}
    gateway = {**deepcopy(controller), 'id': 'gateway-id', 'kind': 'GATEWAY'}
    existing = [controller, gateway, foreign, non_host] if hosts else [foreign, non_host]
    options = ({'derivation_fact_ids': [selected]} if derived else
               {'inventory_target': {'fact_id': selected, 'names': [],
                                     'member': None, 'minimum_rows': 1}})
    schema = _reference_schema_for_stage(prepared, {'devices'}, existing_devices=existing, **options)
    alternatives = schema['properties']['inventory_choices']['items']['anyOf']
    sensor = next(row for row in alternatives
                  if row['properties']['choice_kind']['enum'] == ['NEW_SENSOR'])
    row = {**deepcopy(controller), 'id': sensor['properties']['id']['enum'][0],
           'choice_kind': 'NEW_SENSOR', 'kind': 'SENSOR', 'name': 'Motorraumtemperatur',
           'source_fact_ids': [selected], 'owner_device_id': controller['id']}
    value = {**intake.ReferenceDesignProposal().model_dump(mode='json'),
             'inventory_complete': True, 'inventory_choices': [row]}
    return schema, value, controller, gateway


@pytest.mark.parametrize('derived', [False, True])
def test_native_owner_accepts_same_profile_host_ids_and_unknown(derived):
    schema, value, controller, gateway = owner_case(derived=derived)
    validator = Draft202012Validator(schema)
    for identity in (controller['id'], gateway['id'], None):
        value['inventory_choices'][0]['owner_device_id'] = identity
        validator.validate(value)


@pytest.mark.parametrize('derived', [False, True])
@pytest.mark.parametrize('invalid_owner', ['Motorsteuergerät', 'foreign-controller', 'another-sensor', 'invented-id'])
def test_native_owner_rejects_names_wrong_roles_and_other_profiles(derived, invalid_owner):
    schema, value, _, _ = owner_case(derived=derived)
    value['inventory_choices'][0]['owner_device_id'] = invalid_owner
    assert not Draft202012Validator(schema).is_valid(value)


@pytest.mark.parametrize('derived', [False, True])
def test_native_owner_without_eligible_host_stays_unknown(derived):
    schema, value, _, _ = owner_case(derived=derived, hosts=False)
    validator = Draft202012Validator(schema)
    value['inventory_choices'][0]['owner_device_id'] = None
    validator.validate(value)
    value['inventory_choices'][0]['owner_device_id'] = 'foreign-controller'
    assert not validator.is_valid(value)
