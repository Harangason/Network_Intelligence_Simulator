"""Source-independent private wire schema and mock stage tests; not native acceptance."""
from copy import deepcopy
import json
import httpx
import pytest
from jsonschema import Draft202012Validator
from backend.nis.agent.orchestration import local_reasoner as reasoner, project_intake as intake
from backend.tests.test_reference_port_intent_allocation import prepared_schema
from backend.tests.test_reference_reasoner import (reasoner_with_transport, run_reference, effective_reference_context, complete_design,
    native_communication_rows, replace_native_communication_rows)


def numeric():
    return {'length_bits':16,'data_type':'unsigned','unit':'degC','factor':1,
            'offset_value':0,'min_value':0,'max_value':100,'byte_order':'little_endian',
            'semantic':{'semantic_type':'NUMERIC','meaning':'Temperature'},'data':{}}

def discrete():
    return {'length_bits':8,'data_type':'unsigned','unit':'state','factor':1,
            'offset_value':0,'min_value':None,'max_value':None,'byte_order':'little_endian',
            'semantic':{'semantic_type':'BOOLEAN','meaning':'Requested state'},
            'data':{'enum_values':{'OFF':0,'ON':1}}}


def test_private_shared_wire_schema_reuses_final_semantics_and_preserves_public_schema():
    prepared,_ = prepared_schema()
    before = intake.reference_model_output_schema(prepared)
    schema = reasoner._reference_schema_for_stage(prepared,{'commands'},device_ids=('actuator',))
    wire = schema['$defs']['ReferenceWireDefinition']
    validator = Draft202012Validator(wire)
    assert validator.is_valid(numeric()) and validator.is_valid(discrete())
    malformed = deepcopy(discrete());malformed['semantic']={'type':'BOOLEAN','meaning':'Requested state'}
    assert not validator.is_valid(malformed)
    malformed = numeric();malformed['data']={'minimum':0,'maximum':100};malformed['min_value']=None;malformed['max_value']=None
    assert not validator.is_valid(malformed)
    malformed=discrete();malformed['data']={}
    assert not validator.is_valid(malformed)
    assert intake.reference_model_output_schema(prepared)==before


@pytest.mark.parametrize('wire',[numeric(),discrete()])
def test_canonical_wire_validator_accepts_authored_examples_without_mutation(wire):
    before=deepcopy(wire);intake._validate_reference_wire(wire);assert wire==before


@pytest.mark.parametrize('stage',['commands','communication','functional_dependencies'])
@pytest.mark.parametrize('recoverable',[True,False])
def test_bad_wire_retries_same_stage_before_checkpoint(monkeypatch,stage,recoverable):
    def with_local_dependency(prepared):
        design = complete_design(prepared)
        functions = design['functions']
        from backend.tests.test_reference_design import wire
        design['functional_dependencies'] = [{'id': 'authored-local-dependency',
            'producer_fact_id': functions[0]['source_fact_id'],
            'consumer_fact_ids': [functions[1]['source_fact_id']], 'executor_device_id': 'C',
            'signal_name': 'local-requested-state', 'encoding': wire(),
            'rationale': 'Authored local processing relation, not physical self-transport.'}]
        return design
    instance,prepared,_=reasoner_with_transport(monkeypatch,
        design_factory=with_local_dependency if stage == 'functional_dependencies' else complete_design)
    provider=instance.client._transport.handler;contexts=[];rejected=[]
    class CheckpointSpy:
        def __init__(self): self.saved=[]
        def path_for(self,payload): return 'synthetic'
        def read(self,path): return None
        def save(self,path,body): self.saved.append(deepcopy(body))
    checkpoint=CheckpointSpy()
    async def source_checkpoints(*args,**kwargs): return checkpoint
    monkeypatch.setattr(instance,'_source_checkpoints',source_checkpoints)
    def respond(request):
        response=provider(request)
        if request.url.path.endswith('/show'):return response
        payload=json.loads(request.content)
        context=effective_reference_context(payload['messages'])
        allowed = context.get('output_fields_for_this_stage', [])
        if (stage not in allowed or (stage != 'functional_dependencies' and allowed != [stage])):return response
        body=response.json();choice=json.loads(body['message']['content'])
        rows=(choice['commands'] if stage=='commands' else choice['functional_dependencies']
              if stage=='functional_dependencies' else native_communication_rows(choice))
        if not rows:return response
        contexts.append(deepcopy(context))
        if len(contexts)>1 and recoverable:return response
        wire=rows[0]['definition'] if stage=='commands' else rows[0]['encoding']
        wire['semantic']={'type':'BOOLEAN','meaning':'WIRE_STAGE_SENTINEL'}
        if stage == 'communication':
            replace_native_communication_rows(choice, rows)
        rejected.append(True)
        return httpx.Response(200,json={**body,'message':{'content':json.dumps(choice)}})
    monkeypatch.setattr(instance.client._transport,'handler',respond)
    if recoverable:
        result=run_reference(instance,prepared)
        assert result['source_evidence']==prepared['source_evidence']
        assert result['canonical_writes'] is False and result['approval_required'] is True
    else:
        with pytest.raises(ValueError,match='Referenzkodierung'):
            run_reference(instance,prepared)
    assert len(contexts)>=2 and contexts[0]['planning_stage']==contexts[1]['planning_stage']
    assert contexts[0]['current_candidate']==contexts[1]['current_candidate']
    assert contexts[0]['original_source']==contexts[1]['original_source']
    assert all('WIRE_STAGE_SENTINEL' not in json.dumps(body) for body in checkpoint.saved)
    if not recoverable: assert len(rejected)==2
