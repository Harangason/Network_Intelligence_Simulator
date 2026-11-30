"""Source-independent mock-provider checks; not native acceptance."""
from copy import deepcopy
import json
import httpx
import pytest
from backend.nis.agent.orchestration import project_intake as intake, local_reasoner as reasoner
from backend.tests.test_reference_port_intent_allocation import prepared_schema
from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY
from jsonschema import Draft202012Validator
from backend.tests.test_reference_reasoner import reasoner_with_transport, run_reference, effective_reference_context
from backend.tests.test_reference_design import lin_reference_configuration

def test_schema_binds_existing_port_technology_and_preserves_public_schema():
    prepared,_ = prepared_schema()
    before = intake.reference_model_output_schema(prepared)
    ports = [{'id':'gpio-port','technology':'gpio'}, {'id':'i2c-port','technology':'i2c'}]
    schema = reasoner._reference_schema_for_stage(prepared, {'ports'}, port_ids=('gpio-port','i2c-port'), existing_ports=ports)
    keyed = schema['properties']['port_parameters']['properties']
    for port in ports:
        parameters = keyed[port['id']]['properties']['parameters']
        roles = DEFAULT_TECHNOLOGY_REGISTRY.parameter_roles(port['technology'])
        assert set(parameters['properties']) == {key for key,role in roles.items() if role == 'CONFIGURATION'}
        assert parameters['additionalProperties'] is False
        assert not parameters.get('required')
    gpio = Draft202012Validator(keyed['gpio-port']['properties']['parameters'])
    i2c = Draft202012Validator(keyed['i2c-port']['properties']['parameters'])
    assert not gpio.is_valid({'i2c_mode':'STANDARD'})
    assert not i2c.is_valid({'gpio_direction':'DIGITAL_OUTPUT'})
    assert gpio.is_valid({}) and i2c.is_valid({})
    assert intake.reference_model_output_schema(prepared)==before
    with pytest.raises(ValueError, match='Anschlussidentitäten'):
        reasoner._reference_schema_for_stage(prepared, {'ports'}, port_ids=('absent',), existing_ports=ports)
    with pytest.raises(ValueError, match='Anschlussidentitäten'):
        reasoner._reference_schema_for_stage(prepared, {'ports'}, port_ids=('gpio-port',), existing_ports=ports+[ports[0]])

@pytest.mark.parametrize(('technology','bad'), [
    ('gpio', {'bitrate_bps':100000,'i2c_endpoint_role':'CONTROLLER','i2c_mode':'STANDARD'}),
    ('i2c', {'gpio_direction':'DIGITAL_OUTPUT','gpio_drive':'PUSH_PULL'})])
def test_cross_technology_parameters_rejected_without_mutating_input(technology,bad):
    port={'id':'selected-port','technology':technology,'parameters':bad}
    before=deepcopy(port)
    with pytest.raises(ValueError,match='selected-port'):
        intake.validate_reference_port_parameters(port)
    assert port==before

def test_missing_evidence_remains_unverified_and_does_not_manufacture_hardware():
    port={'id':'lin-port','technology':'lin','parameters':lin_reference_configuration()}
    before=deepcopy(port)
    findings, qualification=intake.validate_reference_port_parameters(port)
    assert qualification and all(item['qualification']=='UNVERIFIED' and item['hardware_evidence'] is False for item in qualification)
    assert all(item['finding']['code']=='TECHNOLOGY_PARAMETER_MISSING' for item in qualification)
    assert port==before

@pytest.mark.parametrize('bad', [{'i2c_mode': 'STANDARD'}, {'bitrate_bps': 'fast'}, {'bitrate_bps': False}])
@pytest.mark.parametrize('recoverable',[True,False])
def test_foreign_port_parameters_retry_before_checkpoint_and_communication(monkeypatch,recoverable,bad):
    instance,prepared,_=reasoner_with_transport(monkeypatch)
    provider=instance.client._transport.handler
    captured=[];rejected=[]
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
        if request.url.path.endswith('/show'): return response
        payload=json.loads(request.content)
        if 'port_parameters' not in payload['format']['properties']: return response
        context=effective_reference_context(payload['messages']);captured.append(deepcopy(context))
        if len(captured)>1 and recoverable: return response
        body=response.json();choice=json.loads(body['message']['content']); key=next(iter(choice['port_parameters']))
        choice['port_parameters'][key]['parameters']=deepcopy(bad)
        choice['port_parameters'][key]['rationale']='FOREIGN_PORT_PARAMETER_SENTINEL'
        rejected.append(key)
        return httpx.Response(200,json={**body,'message':{'content':json.dumps(choice)}})
    monkeypatch.setattr(instance.client._transport,'handler',respond)
    if recoverable:
        result=run_reference(instance,prepared)
        assert result['source_evidence']==prepared['source_evidence']
        assert result['canonical_writes'] is False and result['approval_required'] is True
    else:
        with pytest.raises(ValueError,match=next(iter(bad))):
            run_reference(instance,prepared)
    assert len(captured)>=2 and captured[0]['port_ids_for_this_stage']==captured[1]['port_ids_for_this_stage']
    assert captured[0]['current_candidate']==captured[1]['current_candidate']
    assert captured[0]['original_source']==captured[1]['original_source']
    assert all('FOREIGN_PORT_PARAMETER_SENTINEL' not in json.dumps(body) for body in checkpoint.saved)
    if not recoverable:
        assert len(rejected)==2
        assert not any('communication_choices' in json.dumps(body) for body in checkpoint.saved)


def test_legacy_parameter_aliases_keep_the_same_public_validation_and_unverified_evidence():
    canonical = {'id': 'lin-alias-port', 'technology': 'lin', 'parameters': lin_reference_configuration()}
    legacy = deepcopy(canonical)
    legacy['parameters']['bitrate'] = legacy['parameters'].pop('lin_bitrate_bps')
    before = deepcopy(legacy)
    assert intake.validate_reference_port_parameters(legacy) == intake.validate_reference_port_parameters(canonical)
    assert legacy == before
