"""Real checkpoint + mock-provider negative/retry checks, no native inference."""
from copy import deepcopy
import json
import httpx
import pytest
from backend.nis.agent.orchestration.local_reasoner import ReferenceReplyCheckpoints
from backend.nis.infrastructure.storage.saved_storage import ProjectArtifactStore
from backend.tests.test_reference_reasoner import reasoner_with_transport, run_reference, effective_reference_context


@pytest.mark.parametrize('fault,field', [
    ('duplicate_measurement','measurements'),
    ('duplicate_command','commands'),
    ('unknown_measurement_id','measurements'),
])
def test_invalid_io_never_becomes_a_checkpoint_and_same_stage_is_retried(monkeypatch, tmp_path, fault, field):
    monkeypatch.setenv('SIMULATOR_SAVED_ROOT',str(tmp_path))
    instance,prepared,observed=reasoner_with_transport(monkeypatch)
    checkpoints=ReferenceReplyCheckpoints(ProjectArtifactStore('io-admission-checkpoint'), {'source':'original-test-source'})
    saved=[]; real_save=checkpoints.save
    def save(path, body):
        saved.append(deepcopy(body))
        return real_save(path,body)
    checkpoints.save=save
    async def checkpoint_factory(*args): return checkpoints
    monkeypatch.setattr(instance,'_source_checkpoints',checkpoint_factory)
    provider=instance.client._transport.handler
    rejected=[]
    def respond(request):
        response=provider(request)
        if request.url.path.endswith('/show') or rejected: return response
        context=effective_reference_context(json.loads(request.content)['messages'])
        if context['output_fields_for_this_stage'] != [field]: return response
        body=response.json(); candidate=json.loads(body['message']['content']); rows=candidate[field]
        assert rows
        if fault.startswith('duplicate_'): rows.append(deepcopy(rows[0]))
        else: rows[0]['measurement_id']='unknown-measurement-id'
        body['message']['content']=json.dumps(candidate)
        rejected.append(deepcopy(body))
        return httpx.Response(200,json=body)
    monkeypatch.setattr(instance.client._transport,'handler',respond)
    before=deepcopy(prepared)
    result=run_reference(instance,prepared)
    assert len(rejected)==1 and rejected[0] not in saved
    expected_stage={'measurements':'Messgrößen des konkreten Sensors','commands':'Stellbefehle des konkreten Aktors'}[field]
    calls=result['model_calls']
    at=next(i for i,row in enumerate(calls) if row['stage']==expected_stage and row['validation_status']=='REJECTED')
    assert calls[at+1]['stage']==expected_stage and calls[at+1]['validation_status']=='VALIDATED'
    attempts=[row for row in observed if row['planning_stage']==expected_stage]
    assert len(attempts)>=2 and attempts[0]['device_ids_for_this_stage']==attempts[1]['device_ids_for_this_stage']
    assert attempts[0]['current_candidate']==attempts[1]['current_candidate']
    assert attempts[0]['original_source']==attempts[1]['original_source']==prepared['source_evidence']['source_text']
    assert prepared==before and result['canonical_writes'] is False
    selected=attempts[0]['device_ids_for_this_stage']
    selected_names={row['name'] for row in attempts[0]['current_candidate']['devices'] if row['id'] in selected}
    assert len(selected_names)==len(selected)
    final_ids={row['id'] for row in result['proposal']['devices'] if row['name'] in selected_names}
    assert len(final_ids)==len(selected_names)
    assert any(row['device_id'] in final_ids for row in result['proposal'][field])
    assert len({row['device_id'] for row in result['proposal'][field]})==len(result['proposal'][field])
