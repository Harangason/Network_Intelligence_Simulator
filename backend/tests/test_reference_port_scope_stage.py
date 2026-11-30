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


class NextParameterStageReached(Exception):
    pass


@pytest.mark.parametrize('recoverable',[True,False])
@pytest.mark.parametrize('force_rebase',[False,True])
def test_cross_technology_scope_retry_before_checkpoint_and_next_phase(monkeypatch,recoverable,force_rebase):
    instance,prepared,_=reasoner_with_transport(monkeypatch)
    from backend.nis.agent.orchestration.reference_token_budget import ReferenceTokenBudget
    original_admit=ReferenceTokenBudget.admit
    async def bounded_admit(self,messages):
        if force_rebase and messages and 'nis_scope_repair_readonly=' in messages[-1].get('content','') and any(row.get('role')=='assistant' and 'SCOPE_COLLISION_SENTINEL' in row.get('content','') for row in messages):
            raise ValueError('synthetic budget requires rebase')
        return await original_admit(self,messages)
    monkeypatch.setattr(ReferenceTokenBudget,'admit',bounded_admit)
    provider=instance.client._transport.handler
    contexts=[];raw_rejected=[];requests=[]; next_context=[]
    class CheckpointSpy:
        def __init__(self): self.saved=[]; self.paths={}
        def path_for(self,payload):
            key=json.dumps(payload,sort_keys=True);self.paths[key]=deepcopy(payload);return key
        def read(self,path): return None
        def save(self,path,body): self.saved.append((path,deepcopy(body)))
    checkpoint=CheckpointSpy()
    async def source_checkpoints(*args,**kwargs): return checkpoint
    monkeypatch.setattr(instance,'_source_checkpoints',source_checkpoints)
    def respond(request):
        if request.url.path.endswith('/show'): return provider(request)
        payload=json.loads(request.content); fields=payload['format']['properties']
        if 'scope_repairs_by_device' in fields:
            requests.append(('repair',deepcopy(payload)))
            result={}
            for owner, definition in fields['scope_repairs_by_device']['properties'].items():
                result[owner]={index:{'network_scope':((collision_scope[0] if index=='0' else 'scope_'+str(i)+'_'+index) if recoverable else collision_scope[0]),
                                     'rationale':'Test-authored segment proposal.'}
                               for i,index in enumerate(definition['properties'])}
            raw=json.dumps({'scope_repairs_by_device':result}); raw_rejected.append(raw)
            return httpx.Response(200,json={'message':{'content':raw},'done':True,'done_reason':'stop',
                                             'prompt_eval_count':500,'eval_count':200})
        if 'port_parameters' in fields:
            context=effective_reference_context(payload['messages']);next_context.append(deepcopy(context))
            raise NextParameterStageReached()
        result=provider(request)
        if 'port_groups_by_device' not in fields: return result
        if requests: return result
        context=effective_reference_context(payload['messages']);contexts.append(deepcopy(context))
        requests.append(('groups',deepcopy(payload)))
        body=result.json();choice=json.loads(body['message']['content'])
        owner=next(iter(choice['port_groups_by_device']))
        groups=choice['port_groups_by_device'][owner]['connections']
        extra=deepcopy(groups[0]);extra['technology']='i2c' if groups[0]['technology']!='i2c' else 'gpio'
        extra['rationale']='SCOPE_COLLISION_SENTINEL';groups.append(extra)
        collision_scope.append(groups[0]['network_scope'])
        raw=json.dumps(choice);raw_rejected.append(raw)
        return httpx.Response(200,json={**body,'message':{'content':raw}})
    collision_scope=[]
    monkeypatch.setattr(instance.client._transport,'handler',respond)
    if recoverable:
        with pytest.raises(NextParameterStageReached): run_reference(instance,prepared)
    else:
        with pytest.raises(ValueError,match='Netzsegmentidentität'): run_reference(instance,prepared)
    assert [entry[0] for entry in requests][:2]==['groups','repair']
    feedback=requests[1][1]['messages'][-1]['content']
    assert 'nis_scope_repair_readonly=' in feedback
    mapping=json.loads(feedback.split('nis_scope_repair_readonly=',1)[1])
    assert mapping['status']=='REJECTED_UNCONFIRMED_MODEL_PROPOSAL'
    assert all({'technology','role','count','network_scope','repair_target'} <= set(group) for groups in mapping['groups'].values() for group in groups.values())
    if force_rebase: assert not any(row.get('role')=='assistant' and 'SCOPE_COLLISION_SENTINEL' in row.get('content','') for row in requests[1][1]['messages'])
    assert len(contexts)==1 and len(raw_rejected)==2
    assert all(body['message']['content']!=raw_rejected[0] for _,body in checkpoint.saved)
    if not recoverable:
        assert all(body['message']['content']!=raw_rejected[1] for _,body in checkpoint.saved)
        assert not next_context
        assert not any('communication_choices' in json.dumps(checkpoint.paths[path]) for path,_ in checkpoint.saved)
    else:
        assert any(body['message']['content']==raw_rejected[1] for _,body in checkpoint.saved)
        assert len(next_context)==1
        current=next_context[0]['current_candidate']
        assert next_context[0]['original_source']==contexts[0]['original_source']
        assert {row['id'] for row in current['devices']}=={row['id'] for row in contexts[0]['current_candidate']['devices']}
        facts=prepared['facts'];devices={row['id']:row for row in current['devices']}; scopes={}
        for record in current['ports']:
            fact=facts[devices[record['device_id']]['source_fact_ids'][0]]
            profile=tuple(intake.document_system_scope(fact.get('source_context',[])))
            scopes[record['network_scope']]=intake.validate_reference_port_scope(scopes,record,profile)


def test_distinct_literal_scope_names_preserve_distinct_profiles_and_technologies():
    first = {'original-i2c': intake.validate_reference_port_scope({}, port('p1', 'i2c', 'original-i2c'), ('first',))}
    before = deepcopy(first)
    identity = intake.validate_reference_port_scope(first, port('p2', 'gpio', 'original-gpio'), ('second',))
    assert identity == (('second',), 'gpio', 'p2') and first == before
