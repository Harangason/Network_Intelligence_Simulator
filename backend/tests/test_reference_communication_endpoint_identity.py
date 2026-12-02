"""Replay the actual native typo through private grammar and final authority."""
from pathlib import Path
from copy import deepcopy
import json
import pytest
from jsonschema import Draft202012Validator,ValidationError
from backend.nis.agent.orchestration import local_reasoner as reasoner,project_intake as intake


def saved_stage():
    fixture=json.loads((Path(__file__).resolve().parent/'fixtures/native-communication-endpoint-stage-20261202.json').read_bytes())
    context=fixture['context'];binding=fixture['binding']
    prepared={key:binding[key] for key in ('project_id','source_sha256','request_sha256')}
    prepared.update(catalog=context['registered_catalogs'],facts=context['original_facts'],reference_sources=context['reference_sources'])
    current={**context['current_candidate'],'communication':context['known_communication']}
    producers=context['producer_device_ids_for_this_stage']
    primary=reasoner._reference_primary_slot_bindings(prepared,current,producers)
    all_primary=reasoner._reference_primary_slot_bindings(prepared,{**current,'communication':[]},tuple(row['id'] for row in current['devices'] if row['kind'] in {'CONTROLLER','GATEWAY','SENSOR','ACTUATOR'}))
    ids=reasoner._reference_communication_slot_ids(prepared,current,producers,context.get('communication_page',0),primary,all_primary)
    schema=reasoner._reference_schema_for_stage(prepared,{'communication'},producer_ids=producers,
        communication_context=context['selected_communication_context'],communication_state=current,primary_slots=primary,communication_ids=ids)
    reply=fixture['response']
    decoded=intake.document_response_json(reply['message']['content'])
    return current,primary,ids,schema,decoded


def test_actual_native_typo_is_rejected_by_existing_identity_choices():
    current,primary,ids,schema,decoded=saved_stage()
    # The previous real request accepted the private shape, but its final
    # endpoint guard rejected the truncated recipient. Preserve that FAIL.
    with pytest.raises(ValidationError):Draft202012Validator(schema).validate(decoded)
    peers={row['id'] for row in current['devices']}
    assert any(value not in peers for row in decoded['primary_measurement_slots'].values() for value in row['consumer_device_ids'])
    data=deepcopy(decoded)
    reasoner._reference_expand_communication_page(data,primary,ids)
    with pytest.raises(ValueError,match='Geräteidentitäten'):
        intake.validate_reference_communication_endpoints(data['communication'][0],{row['id']:row for row in current['devices']},{row['id']:row for row in current['ports']})


@pytest.mark.parametrize('which',['device','port'])
def test_private_schema_preserves_real_choices_but_excludes_foreign_identifiers(which):
    current,primary,ids,schema,_=saved_stage()
    producer=next(iter(primary));port=next(row['id'] for row in current['ports'] if row['device_id']==producer)
    peers={row['id'] for row in current['devices'] if row['id']!=producer and row['kind'] in {'CONTROLLER','GATEWAY','SENSOR','ACTUATOR'}}
    expected_ports={row['id'] for row in current['ports'] if row['device_id'] in peers}
    variants=schema['properties']['primary_measurement_slots']['properties'][producer]['anyOf']
    assert variants
    for variant in variants:
        key='consumer_device_ids' if which=='device' else 'consumer_port_ids'
        actual=set(variant['properties'][key]['items']['enum'])
        assert actual==(peers if which=='device' else expected_ports)
        assert '__foreign__' not in actual and (producer if which=='device' else port) not in actual
