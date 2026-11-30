"""Port network scope validation; mocks only, not native acceptance."""
from copy import deepcopy
import json
import httpx
import pytest
from backend.nis.agent.orchestration import project_intake as intake
from backend.tests.test_reference_reasoner import reasoner_with_transport, run_reference, effective_reference_context


def port(identity, technology, scope='shared'):
    return {'id':identity,'technology':technology,'network_scope':scope}


def test_same_scope_same_technology_and_profile_is_valid_without_mutation():
    empty={}
    one={'shared': intake.validate_reference_port_scope(empty,port('p1','i2c'),('profile',))}
    before=deepcopy(one)
    two=intake.validate_reference_port_scope(one,port('p2','i2c'),('profile',))
    assert empty=={} and one==before
    assert two==(('profile',),'i2c','p2')


@pytest.mark.parametrize(('second','profile'),[(port('p2','gpio'),('profile',)),(port('p2','i2c'),('other',))])
def test_same_scope_rejects_distinct_technology_or_source_profile(second,profile):
    first={'shared': intake.validate_reference_port_scope({},port('p1','i2c'),('profile',))}; before=deepcopy(first)
    with pytest.raises(ValueError,match='p1.*i2c.*p2'):
        intake.validate_reference_port_scope(first,second,profile)
    assert first==before


@pytest.mark.parametrize('recoverable',[True,False])
def test_cross_technology_scope_retry_before_checkpoint_and_next_phase(monkeypatch,recoverable):
    instance,prepared,_=reasoner_with_transport(monkeypatch)
    provider=instance.client._transport.handler
    contexts=[];rejected=[]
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
        if 'port_groups_by_device' not in payload['format']['properties']: return response
        context=effective_reference_context(payload['messages']);contexts.append(deepcopy(context))
        if len(contexts)>1 and recoverable: return response
        body=response.json();choice=json.loads(body['message']['content'])
        owner=next(iter(choice['port_groups_by_device']))
        groups=choice['port_groups_by_device'][owner]['connections']
        additional=deepcopy(groups[0]);additional['technology']='i2c' if groups[0]['technology']!='i2c' else 'gpio'
        additional['rationale']='SCOPE_COLLISION_SENTINEL'
        groups.append(additional);rejected.append(owner)
        return httpx.Response(200,json={**body,'message':{'content':json.dumps(choice)}})
    monkeypatch.setattr(instance.client._transport,'handler',respond)
    if recoverable:
        result=run_reference(instance,prepared)
        assert result['source_evidence']==prepared['source_evidence']
        assert result['canonical_writes'] is False and result['approval_required'] is True
    else:
        with pytest.raises(ValueError,match='Netzsegmentidentität'):
            run_reference(instance,prepared)
    assert len(contexts)>=2 and contexts[0]['device_ids_for_this_stage']==contexts[1]['device_ids_for_this_stage']
    assert contexts[0]['current_candidate']==contexts[1]['current_candidate']
    assert contexts[0]['original_source']==contexts[1]['original_source']
    assert all('SCOPE_COLLISION_SENTINEL' not in json.dumps(body) for body in checkpoint.saved)
    if not recoverable:
        assert len(rejected)==2
        assert not any('communication_choices' in json.dumps(body) for body in checkpoint.saved)


def test_distinct_literal_scope_names_preserve_distinct_profiles_and_technologies():
    first = {'original-i2c': intake.validate_reference_port_scope({}, port('p1', 'i2c', 'original-i2c'), ('first',))}
    before = deepcopy(first)
    identity = intake.validate_reference_port_scope(first, port('p2', 'gpio', 'original-gpio'), ('second',))
    assert identity == (('second',), 'gpio', 'p2') and first == before
