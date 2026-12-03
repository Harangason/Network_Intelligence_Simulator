"""General private identity allocation; public validation still rejects duplicates."""
from copy import deepcopy
from pathlib import Path
import json
import pytest
from backend.nis.agent.orchestration import local_reasoner as reasoner, project_intake as intake


def binding(known=(), page=0):
    return reasoner._reference_communication_slot_ids(
        {'source_sha256':'a'*64, 'request_sha256':'b'*64},
        {'communication':list(known)}, ['sensor','controller'], page, {'sensor':'measurement:source'})


def framed(ids, primary, extras=(), complete=True):
    return {'communication':[], 'communication_choices':[], 'communication_complete':complete,
        'primary_measurement_slots':{'sensor':deepcopy(primary)},
        'communication_by_id':{identity:deepcopy(extras[i]) if i < len(extras) else None
                               for i,identity in enumerate(ids['additional'])}}


def test_reserved_ids_are_deterministic_retry_safe_and_disjoint_from_prior_pages():
    first=binding()
    assert first==binding()  # retry of the same unaccepted page
    all_ids=[*first['primary'].values(),*first['additional']]
    assert len(set(all_ids))==4
    previous=[{'id':key} for key in all_ids]
    later=reasoner._reference_communication_slot_ids(
        {'source_sha256':'a'*64,'request_sha256':'b'*64}, {'communication':previous},
        ['controller'],1,{}, {'sensor':'measurement:source'})
    assert not set(all_ids) & set(later['additional'])
    assert later['all_primary']==first['all_primary']
    with pytest.raises(ValueError):
        binding([{'id':'duplicate'},{'id':'duplicate'}])


def test_captured_duplicate_is_rejected_without_dedup_or_renaming():
    original=Path(__file__).resolve().parent/'fixtures/native-communication-duplicate-id-20261201.json'
    response=json.loads(original.read_bytes())
    decoded=json.loads(response['message']['content']) if 'message' in response else response
    # Keep the actual source values and IDs. The old framing remains rejected
    # by the real decoder when a request uses reserved identity slots.
    assert 'msg-temperature-cyclic-1' in json.dumps(decoded)
    with pytest.raises(ValueError):
        reasoner._reference_expand_communication_page(deepcopy(decoded),{'sensor':'measurement:source'},binding())


def test_distinct_equal_encoded_values_stay_distinct_and_keep_request_reference():
    ids=binding()
    primary={'source_port_id':'p','signal_name':'shared','encoding':{'unit':'degC'}}
    first={'producer_device_id':'controller','role':'REQUEST','source_port_id':'c','encoding':{'unit':'code'}}
    second={**deepcopy(first),'request_communication_id':'extra:'+ids['additional'][0]}
    data=framed(ids,primary,[first,second])
    assert reasoner._reference_expand_communication_page(data,{'sensor':'measurement:source'},ids)
    rows=data['communication']
    assert len(rows)==3 and len({row['id'] for row in rows})==3
    assert rows[1]['encoding']==rows[2]['encoding']==first['encoding']
    assert rows[2]['request_communication_id']==rows[1]['id']
    assert rows[0]['source_port_id']=='p' and rows[0]['role']=='MEASUREMENT'
    assert primary.get('id') is None  # caller-owned input untouched


@pytest.mark.parametrize('which',['primary-id','extra-id','occupied-key','too-many','primary-role','empty-continuation'])
def test_native_framing_rejects_identity_override_foreign_slots_and_empty_continuation(which):
    ids=binding();data=framed(ids,{'source_port_id':'p'})
    if which=='primary-id':data['primary_measurement_slots']['sensor']['id']='forged'
    elif which=='extra-id':data['communication_by_id'][ids['additional'][0]]={'id':'forged'}
    elif which=='occupied-key':
        ids['occupied'].append('extra:'+ids['additional'][0])
        data['communication_by_id'][ids['additional'][0]]={'producer_device_id':'controller'}
    elif which=='too-many':data['communication_by_id']['fourth-extra']=None
    elif which=='primary-role':data['primary_measurement_slots']['sensor']['role']='FEEDBACK'
    else:
        ids={'primary':{},'additional':list(ids['additional'])+[ids['primary']['sensor']],'occupied':[]}
        data={'communication':[],'communication_choices':[], 'communication_complete':False,
              'communication_by_id':{key:None for key in ids['additional']}}
    with pytest.raises(ValueError):
        reasoner._reference_expand_communication_page(data,{'sensor':'measurement:source'} if ids['primary'] else {},ids)


def test_public_duplicate_guard_still_rejects_old_or_external_proposals():
    with pytest.raises(ValueError):
        intake._reference_unique([{'id':'one'},{'id':'one'}],'id','Kommunikation')


@pytest.mark.parametrize('bad',['missing','self','wrong-sender','wrong-consumer'])
def test_bus_response_cannot_checkpoint_a_missing_or_foreign_request(bad):
    request={'id':'request','producer_device_id':'controller','consumer_device_ids':['sensor']}
    response={'id':'response','producer_device_id':'sensor','consumer_device_ids':['controller'],
              'transmission_mode':'ON_REQUEST','request_source':'bus_message','request_communication_id':'request'}
    if bad=='missing':response['request_communication_id']='unused-reserved-slot'
    elif bad=='self':response['request_communication_id']='response'
    elif bad=='wrong-sender':request['producer_device_id']='foreign'
    else:request['consumer_device_ids']=['foreign']
    with pytest.raises(ValueError):
        intake.validate_reference_communication_request(response,[request,response])


def test_request_on_previous_page_or_later_in_same_page_uses_same_actual_relationship():
    request={'id':'request','producer_device_id':'controller','consumer_device_ids':['sensor']}
    response={'id':'response','producer_device_id':'sensor','consumer_device_ids':['controller'],
              'transmission_mode':'ON_REQUEST','request_source':'bus_message','request_communication_id':'request'}
    intake.validate_reference_communication_request(response,[request,response])
    intake.validate_reference_communication_request(response,[response,request])
    with pytest.raises(ValueError,match='Doppelter Schlüssel'):
        intake.document_response_json('{"communication_by_id":{"same":null,"same":{"role":"FEEDBACK"}}}')


def test_unknown_forward_request_is_partial_only_and_later_relationship_is_rechecked():
    response={'id':'response','producer_device_id':'sensor','consumer_device_ids':['controller'],
              'transmission_mode':'ON_REQUEST','request_source':'bus_message','request_communication_id':'future-request'}
    intake.validate_reference_communication_request(response,[response],allow_pending=True)
    with pytest.raises(ValueError):
        intake.validate_reference_communication_request(response,[response])
    request={'id':'future-request','producer_device_id':'controller','consumer_device_ids':['sensor']}
    intake.validate_reference_communication_request(response,[response,request],allow_pending=True)
    request['consumer_device_ids']=['foreign']
    with pytest.raises(ValueError):
        intake.validate_reference_communication_request(response,[response,request],allow_pending=True)


def test_future_primary_identity_is_known_before_sender_selection_and_cannot_be_stolen():
    prepared={'source_sha256':'a'*64,'request_sha256':'b'*64}
    all_slots={'sensor':'measurement:source','later':'measurement:later'}
    first=reasoner._reference_communication_slot_ids(prepared,{'communication':[]},['sensor'],0,{'sensor':all_slots['sensor']},all_slots)
    later=reasoner._reference_communication_slot_ids(prepared,{'communication':[]},['later'],4,{'later':all_slots['later']},all_slots)
    assert first['all_primary']['later']==later['primary']['later']
    data=framed(first,{'source_port_id':'p'})
    data['communication_by_id']={later['primary']['later']:{'source_port_id':'p'}}
    reasoner._reference_expand_communication_page(data,{'sensor':all_slots['sensor']},first)
    assert data['communication'][0]['id']==first['primary']['sensor']
    assert data['communication'][1]['id']=='extra:'+later['primary']['later']
    assert len({row['id'] for row in data['communication']})==2
