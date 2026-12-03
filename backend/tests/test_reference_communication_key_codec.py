"""Mechanical private keys, canonical identities, and unchanged semantic gates."""
from copy import deepcopy
from pathlib import Path
import json
import pytest
from backend.nis.agent.orchestration import local_reasoner as reasoner,project_intake as intake


def ids(known=()):
    return {'primary':{'sensor':'derived-primary'},'all_primary':{'sensor':'derived-primary'},
            'occupied':['derived-primary',*known],'additional':['one','two','three']}


def page(values):
    return {'communication':[],'communication_choices':[], 'communication_complete':True,
            'primary_measurement_slots':{'sensor':{'source_port_id':'sensor-port','encoding':{'unit':'degC'}}},
            'communication_by_id':deepcopy(values)}


def test_model_using_primary_id_as_private_extra_key_keeps_two_distinct_messages():
    extra={'producer_device_id':'sensor','role':'FEEDBACK','value_origin_ref':None,'encoding':{'unit':'degC'}}
    data=page({'derived-primary':extra})
    reasoner._reference_expand_communication_page(data,{'sensor':'measurement:source'},ids())
    assert [row['id'] for row in data['communication']]==['derived-primary','extra:derived-primary']
    assert data['communication'][0]['role']=='MEASUREMENT'
    assert data['communication'][1]['role']=='FEEDBACK' and data['communication'][1]['value_origin_ref'] is None
    assert extra.get('id') is None  # The authored value is preserved, not repaired or discarded.


def test_same_private_key_on_later_page_is_rejected_without_suffix_or_drop():
    with pytest.raises(ValueError):
        reasoner._reference_expand_communication_page(page({'same':{'signal_name':'second'}}),{'sensor':'measurement:source'},ids(['extra:same']))
    with pytest.raises(ValueError,match='Doppelter Schlüssel'):
        intake.document_response_json('{"communication_by_id":{"same":{},"same":{}}}')


def test_equal_encoded_values_with_different_keys_remain_separate():
    value={'producer_device_id':'controller','role':'STATUS','encoding':{'unit':'code'}}
    data=page({'left':value,'right':value})
    reasoner._reference_expand_communication_page(data,{'sensor':'measurement:source'},ids())
    assert len(data['communication'])==3
    assert {row['id'] for row in data['communication'][1:]}=={'extra:left','extra:right'}
    assert data['communication'][1]['encoding']==data['communication'][2]['encoding']==value['encoding']


@pytest.mark.parametrize('bad',['missing','extra:','extra:has space','extra:bad\nkey'])
def test_nonissuable_forward_reference_is_rejected_before_checkpoint(bad):
    data=page({'reply':{'transmission_mode':'ON_REQUEST','request_source':'bus_message','request_communication_id':bad}})
    with pytest.raises(ValueError):
        reasoner._reference_expand_communication_page(data,{'sensor':'measurement:source'},ids())


def test_forward_request_key_resolves_exactly_and_wrong_direction_stays_rejected():
    response={'producer_device_id':'sensor','consumer_device_ids':['controller'],
              'transmission_mode':'ON_REQUEST','request_source':'bus_message','request_communication_id':'extra:poll'}
    data=page({'reply':response})
    reasoner._reference_expand_communication_page(data,{'sensor':'measurement:source'},ids())
    row=data['communication'][1]
    intake.validate_reference_communication_request(row,[row],allow_pending=True)
    with pytest.raises(ValueError):intake.validate_reference_communication_request(row,[row])
    request={'id':reasoner._reference_additional_communication_id('poll'),
             'producer_device_id':'controller','consumer_device_ids':['sensor']}
    intake.validate_reference_communication_request(row,[row,request])
    request['consumer_device_ids']=['foreign']
    with pytest.raises(ValueError):intake.validate_reference_communication_request(row,[row,request],allow_pending=True)


def test_actual_native_duplicate_key_cannot_overwrite_its_primary_value():
    fixture=json.loads((Path(__file__).resolve().parent/'fixtures/native-communication-key-collision-20261202.json').read_bytes())
    response=fixture['response']
    reservation=fixture['reservation']
    decoded=intake.document_response_json(response['message']['content'])
    primary={key:'measurement:source' for key in reservation['primary']}
    assert set(decoded['communication_by_id']) & set(reservation['primary'].values())
    original=deepcopy(decoded)
    reasoner._reference_expand_communication_page(decoded,primary,reservation)
    rows=decoded['communication']
    assert len(rows)==len(original['primary_measurement_slots'])+sum(value is not None for value in original['communication_by_id'].values())
    assert len({row['id'] for row in rows})==len(rows)
    assert all(row['id'].startswith('extra:') for row in rows[len(primary):])
    assert all(row['role']=='MEASUREMENT' for row in rows[:len(primary)])
    intake._reference_unique(rows,'id','Kommunikation')


def test_null_known_keys_do_not_redeclare_or_remove_retained_messages():
    known=[{'id':'extra:retained-a','signal_name':'first'}, {'id':'extra:retained-b','signal_name':'second'}]
    before=deepcopy(known)
    reservation=ids([row['id'] for row in known])
    data=page({'retained-a':None,'retained-b':None})
    assert reasoner._reference_expand_communication_page(data,{'sensor':'measurement:source'},reservation)
    assert [row['id'] for row in data['communication']]==['derived-primary']
    assert known==before


def test_null_known_request_keeps_its_existing_response_relationship():
    request={'id':'extra:poll','producer_device_id':'controller','consumer_device_ids':['sensor']}
    response={'producer_device_id':'sensor','consumer_device_ids':['controller'],
              'transmission_mode':'ON_REQUEST','request_source':'bus_message','request_communication_id':'extra:poll'}
    data=page({'poll':None,'reply':response})
    reasoner._reference_expand_communication_page(data,{'sensor':'measurement:source'},ids(['extra:poll']))
    row=data['communication'][1]
    assert row['id']=='extra:reply' and row['request_communication_id']==request['id']
    intake.validate_reference_communication_request(row,[request,row])
    with pytest.raises(ValueError):
        intake.validate_reference_communication_request(row,[row])


def test_null_new_request_still_cannot_be_used_by_an_authored_response():
    response={'producer_device_id':'sensor','consumer_device_ids':['controller'],
              'transmission_mode':'ON_REQUEST','request_source':'bus_message','request_communication_id':'extra:poll'}
    with pytest.raises(ValueError,match='ungenutzten Anfrageplatz'):
        reasoner._reference_expand_communication_page(page({'poll':None,'reply':response}),{'sensor':'measurement:source'},ids())
