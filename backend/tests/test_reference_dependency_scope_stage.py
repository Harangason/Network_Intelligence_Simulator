"""Mocked stage and shared-final dependency contracts; no native acceptance."""
from copy import deepcopy
import json
import httpx
import pytest
from backend.nis.agent.orchestration import local_reasoner as reasoner, project_intake as intake
from backend.tests.test_reference_reasoner import reasoner_with_transport, run_reference, effective_reference_context, complete_design
from backend.tests.test_reference_design import wire


def inputs():
    facts={'HW':{'kind':'INSTANCE','source_context':[]},'F1':{'kind':'FUNCTION','source_context':[]},'F2':{'kind':'FUNCTION','source_context':[]},'R':{'kind':'REQUIREMENT','source_context':[]}}
    devices={'C':{'id':'C','kind':'CONTROLLER','source_fact_ids':['HW']}}
    functions={key:{'source_fact_id':key,'realization':'ATOMIC','executor_device_ids':['C']} for key in ('F1','F2')}
    item={'id':'dep','producer_fact_id':'F1','consumer_fact_ids':['F2'],'executor_device_id':'C','encoding':wire()}
    return facts,devices,functions,item


def test_same_executor_atomic_same_profile_is_valid_and_does_not_mutate():
    facts,devices,functions,item=inputs();before=deepcopy((facts,devices,functions,item))
    intake.validate_reference_function_dependency(item,functions,devices,facts)
    assert (facts,devices,functions,item)==before


@pytest.mark.parametrize('bad',['requirement','same_fact','composite','wrong_executor','foreign_scope'])
def test_dependency_rejects_invalid_partner_scope_or_executor(bad):
    facts,devices,functions,item=inputs()
    if bad=='requirement':item['consumer_fact_ids']=['R']
    if bad=='same_fact':item['consumer_fact_ids']=['F1']
    if bad=='composite':functions['F2']['realization']='COMPOSITE'
    if bad=='wrong_executor':functions['F2']['executor_device_ids']=['different']
    if bad=='foreign_scope':facts['F2']['source_context']=['Other system']
    with pytest.raises(ValueError):intake.validate_reference_function_dependency(item,functions,devices,facts)


def test_private_decoder_filters_requirement_and_one_function_scope(monkeypatch):
    instance,prepared,_=reasoner_with_transport(monkeypatch)
    ids=[key for key,fact in prepared['facts'].items() if fact['kind']=='FUNCTION']
    requirement=next(key for key,fact in prepared['facts'].items() if fact['kind']=='REQUIREMENT')
    assert len(ids)>=2
    schema=reasoner._reference_schema_for_stage(prepared,{'functions','functional_dependencies'},function_ids=tuple(ids[:2]),existing_functions=[])
    item=schema['$defs']['ReferenceFunctionalDependency']; assert requirement not in item['properties']['consumer_fact_ids']['items']['enum']
    only=deepcopy(prepared);only['facts']={key:value for key,value in prepared['facts'].items() if key==ids[0] or value['kind']!='FUNCTION'}
    schema=reasoner._reference_schema_for_stage(only,{'functions','functional_dependencies'},function_ids=(ids[0],),existing_functions=[])
    assert schema['properties']['functional_dependencies']['maxItems']==0


@pytest.mark.parametrize('recoverable',[True,False])
def test_requirement_as_dependency_consumer_retries_before_checkpoint(monkeypatch,recoverable):
    def design(prepared):
        value=complete_design(prepared);functions=value['functions']
        value['functional_dependencies']=[{'id':'dep','producer_fact_id':functions[0]['source_fact_id'],
          'consumer_fact_ids':[functions[1]['source_fact_id']],'executor_device_id':'C','signal_name':'local-output',
          'encoding':wire(),'rationale':'Source-independent local relation.'}]
        return value
    instance,prepared,_=reasoner_with_transport(monkeypatch,design_factory=design);provider=instance.client._transport.handler;contexts=[]
    requirement=next(key for key,fact in prepared['facts'].items() if fact['kind']=='REQUIREMENT')
    class CheckpointSpy:
        def __init__(self):self.saved=[]
        def path_for(self,payload):return 'synthetic'
        def read(self,path):return None
        def save(self,path,body):self.saved.append(deepcopy(body))
    checkpoint=CheckpointSpy()
    async def source_checkpoints(*args,**kwargs):return checkpoint
    monkeypatch.setattr(instance,'_source_checkpoints',source_checkpoints)
    def respond(request):
        response=provider(request)
        if request.url.path.endswith('/show'):return response
        payload=json.loads(request.content);context=effective_reference_context(payload['messages'])
        if 'functional_dependencies' not in context.get('output_fields_for_this_stage',[]):return response
        body=response.json();choice=json.loads(body['message']['content']);rows=choice['functional_dependencies']
        if not rows:return response
        contexts.append(deepcopy(context))
        if len(contexts)>1 and recoverable:return response
        rows[0]['consumer_fact_ids']=[requirement];rows[0]['rationale']='DEPENDENCY_STAGE_SENTINEL'
        return httpx.Response(200,json={**body,'message':{'content':json.dumps(choice)}})
    monkeypatch.setattr(instance.client._transport,'handler',respond)
    if recoverable:
        result=run_reference(instance,prepared);assert result['source_evidence']==prepared['source_evidence']
        assert result['canonical_writes'] is False and result['approval_required'] is True
    else:
        with pytest.raises(ValueError,match='atomare Funktionen'):run_reference(instance,prepared)
    assert len(contexts)>=2 and contexts[0]['current_candidate']==contexts[1]['current_candidate']
    assert contexts[0]['original_source']==contexts[1]['original_source']
    assert all('DEPENDENCY_STAGE_SENTINEL' not in json.dumps(body) for body in checkpoint.saved)


def test_two_batch_forward_reference_is_pending_then_strictly_validated():
    facts, devices, functions, item = inputs()
    first_batch = {'F1': functions['F1']}
    before = deepcopy((facts, devices, functions, item))
    intake.validate_reference_function_dependency(item, first_batch, devices, facts, pending_function_ids={'F1', 'F2'})
    with pytest.raises(ValueError):
        intake.validate_reference_function_dependency(item, first_batch, devices, facts)
    intake.validate_reference_function_dependency(item, functions, devices, facts)
    assert (facts, devices, functions, item) == before


@pytest.mark.parametrize('bad', ['requirement', 'foreign', 'duplicate', 'self', 'non_atomic', 'executor'])
def test_pending_never_relaxes_known_partner_or_fact_authority(bad):
    facts, devices, functions, item = inputs()
    pending = {'F1', 'F2'}
    if bad == 'requirement':
        item['consumer_fact_ids'] = ['R']; pending.add('R')
    if bad == 'foreign':
        facts['F2']['source_context'] = ['Other system']
    if bad == 'duplicate':
        item['consumer_fact_ids'] = ['F2', 'F2']
    if bad == 'self':
        item['consumer_fact_ids'] = ['F1']
    if bad == 'non_atomic':
        functions['F2']['realization'] = 'COMPOSITE'
    if bad == 'executor':
        functions['F2']['executor_device_ids'] = ['different']
    with pytest.raises(ValueError):
        intake.validate_reference_function_dependency(item, functions if bad in {'non_atomic', 'executor'} else {'F1': functions['F1']}, devices, facts, pending_function_ids=pending)


def test_private_decoder_allows_later_batch_function_but_not_requirement(monkeypatch):
    instance, prepared, _ = reasoner_with_transport(monkeypatch)
    ids = [key for key, fact in prepared['facts'].items() if fact['kind'] == 'FUNCTION']
    requirement = next(key for key, fact in prepared['facts'].items() if fact['kind'] == 'REQUIREMENT')
    assert len(ids) >= 2
    schema = reasoner._reference_schema_for_stage(prepared, {'functions', 'functional_dependencies'}, function_ids=(ids[0],), existing_functions=[])
    allowed = schema['$defs']['ReferenceFunctionalDependency']['properties']['consumer_fact_ids']['items']['enum']
    assert ids[1] in allowed and requirement not in allowed
