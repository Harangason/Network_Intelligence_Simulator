"""Prepared mock-transport checks for selected-sender no-progress feedback."""
from copy import deepcopy
import json
import httpx
import pytest
from backend.tests.test_reference_reasoner import reasoner_with_transport, run_reference, effective_reference_context
from backend.tests.test_reference_communication_pagination import expanded_design

@pytest.mark.parametrize('recoverable', [True, False])
def test_no_progress_retry_keeps_source_selection_and_accepted_messages(monkeypatch, recoverable):
    instance, prepared, _ = reasoner_with_transport(monkeypatch, design_factory=expanded_design)
    handler = instance.client._transport.handler
    rejected, corrections, before = [], [], []
    def respond(request):
        response = handler(request)
        if request.url.path.endswith('/show'):
            return response
        payload = json.loads(request.content)
        if 'communication_by_id' not in payload['format'].get('properties', {}):
            return response
        context = effective_reference_context(payload['messages'])
        if not context['communication_page'] or context['communication_identity_slots']['primary']:
            return response
        if corrections and recoverable:
            return response
        if rejected:
            assert payload['messages'][-2] == {'role':'assistant', 'content':rejected[-1]}
            assert context['producer_device_ids_for_this_stage'] == before[0]['producer_device_ids_for_this_stage']
            assert context['communication_page'] == before[0]['communication_page']
            assert context['known_communication'] == before[0]['known_communication']
            assert context['original_source'] == before[0]['original_source'] == prepared['source_evidence']['source_text']
            marker = '\nnis_communication_progress_correction='
            assert marker in payload['messages'][-1]['content']
            correction = json.loads(payload['messages'][-1]['content'].split(marker,1)[1])
            assert correction['selected_producer_device_ids'] == context['producer_device_ids_for_this_stage']
            assert correction['communication_page'] == context['communication_page']
            assert correction['already_accepted_message_count'] == len(context['known_communication'])
            assert 'später folgende Sender' in correction['instruction']
            corrections.append(correction)
            if recoverable:
                return response
        body = response.json()
        value = json.loads(body['message']['content'])
        value['communication_choices'] = []
        value['communication_by_id'] = {}
        value['communication_complete'] = False
        before[:] = before or [deepcopy(context)]
        content = json.dumps(value, ensure_ascii=False)
        rejected.append(content)
        return httpx.Response(200, json={**body, 'message':{'content':content}})
    monkeypatch.setattr(instance.client._transport, 'handler', respond)
    if recoverable:
        result = run_reference(instance, prepared)
        assert len(rejected) == len(corrections) == 1
        assert result['source_evidence'] == prepared['source_evidence']
        assert result['canonical_writes'] is False and result['approval_required'] is True
        assert len(result['proposal']['communication']) == 9
    else:
        with pytest.raises(ValueError, match='Kommunikationsfortsetzung ohne neue Nachricht'):
            run_reference(instance, prepared)
        assert len(rejected) == 2 and len(corrections) == 1


def test_progress_correction_is_bounded_and_does_not_change_input():
    from backend.nis.agent.orchestration.local_reasoner import _reference_communication_progress_correction
    known = [{'id':f'extra:{i}', 'producer_device_id':'selected'} for i in range(10000)]
    devices = [{'id':'selected','kind':'CONTROLLER'}, {'id':'later','kind':'SENSOR'}]
    before = deepcopy((known, devices))
    result = _reference_communication_progress_correction(known, ['selected'], 7, devices)
    assert result['communication_page'] == 7
    assert result['already_accepted_message_count'] == result['accepted_selected_sender_count'] == 10000
    assert result['later_sender_count'] == 1
    assert len(json.dumps(result, ensure_ascii=False).encode()) < 2300
    assert (known, devices) == before


from backend.nis.agent.orchestration import local_reasoner as reasoner

def test_primary_slot_is_real_progress_with_false_completion():
    value={'communication_choices':[], 'communication_by_id':{}, 'communication_complete':False,
           'primary_measurement_slots':{'s':{'source_port_id':'p'}}}
    ids={'primary':{'s':'derived-s'}, 'additional':['a','b','c'], 'occupied':[]}
    assert reasoner._reference_expand_communication_page(value, {'s':'measurement:origin'}, ids) is False
    assert value['communication']==[{'id':'derived-s','producer_device_id':'s','role':'MEASUREMENT',
        'value_origin_ref':'measurement:origin','source_port_id':'p'}]

def test_empty_true_remains_empty_completion_not_automatic_continuation():
    value={'communication_choices':[], 'communication_by_id':{}, 'communication_complete':True}
    ids={'primary':{}, 'additional':['a','b','c','d'], 'occupied':[]}
    assert reasoner._reference_expand_communication_page(value,{},ids) is True
    assert value['communication']==[]

@pytest.mark.parametrize('bad_complete', [None,'false',0])
def test_malformed_completion_is_not_misclassified_as_no_progress(bad_complete):
    value={'communication_choices':[], 'communication_by_id':{}, 'communication_complete':bad_complete}
    ids={'primary':{}, 'additional':['a','b','c','d'], 'occupied':[]}
    with pytest.raises(ValueError) as caught:reasoner._reference_expand_communication_page(value,{},ids)
    assert not isinstance(caught.value,reasoner._ReferenceCommunicationNoProgress)
    assert 'ausdrückliche communication_complete' in str(caught.value)

def test_other_value_error_retry_has_no_no_progress_correction(monkeypatch):
    instance,prepared,_=reasoner_with_transport(monkeypatch,design_factory=expanded_design)
    handler=instance.client._transport.handler
    rejected=[]; validated=[]; original=[]
    def respond(request):
        response=handler(request)
        if request.url.path.endswith('/show'):return response
        payload=json.loads(request.content)
        if 'communication_by_id' not in payload['format'].get('properties',{}):return response
        context=effective_reference_context(payload['messages'])
        if not context['communication_page'] or context['communication_identity_slots']['primary']:return response
        if validated:return response
        if rejected:
            assert payload['messages'][-2]=={'role':'assistant','content':rejected[0]}
            assert context['producer_device_ids_for_this_stage']==original[0]['producer_device_ids_for_this_stage']
            assert context['communication_page']==original[0]['communication_page']
            assert context['known_communication']==original[0]['known_communication']
            assert context['original_source']==original[0]['original_source']==prepared['source_evidence']['source_text']
            text=payload['messages'][-1]['content']
            assert 'ausdrückliche communication_complete' in text
            assert 'nis_communication_progress_correction=' not in text
            validated.append(True);return response
        body=response.json();value=json.loads(body['message']['content'])
        value['communication_complete']='false';content=json.dumps(value,ensure_ascii=False)
        original.append(deepcopy(context));rejected.append(content)
        return httpx.Response(200,json={**body,'message':{'content':content}})
    monkeypatch.setattr(instance.client._transport,'handler',respond)
    result=run_reference(instance,prepared)
    assert len(rejected)==len(validated)==1
    assert result['canonical_writes'] is False and result['approval_required'] is True
