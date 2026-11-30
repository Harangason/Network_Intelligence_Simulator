"""Mock transport stage/checkpoint tests; never a native or release PASS."""
from copy import deepcopy
import json
import hashlib
import httpx
import pytest
from backend.nis.agent.orchestration import local_reasoner as reasoner
from backend.tests.test_reference_reasoner import reasoner_with_transport, run_reference, effective_reference_context
from backend.tests.test_reference_port_intent_allocation import intent


class StageCheckpointReached(Exception):
    pass


class CheckpointSpy:
    def __init__(self): self.saved = []; self.paths = {}
    def path_for(self, payload):
        key = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        self.paths[key] = deepcopy(payload)
        return key
    def read(self, path): return None
    def save(self, path, body):
        self.saved.append((path, deepcopy(body)))
        content = json.loads(body['message']['content'])
        if 'scope_repairs_by_device' in content or 'port_groups_by_device' in content:
            raise StageCheckpointReached()


def response(body):
    return httpx.Response(200, json={'message': {'content': json.dumps(body)}, 'done': True, 'done_reason': 'stop', 'prompt_eval_count': 500, 'eval_count': 200})


@pytest.mark.parametrize('mode', ['repair', 'unknown', 'ordinary_retry'])
def test_scope_repair_stage_checkpoint_and_other_retry(monkeypatch, mode):
    instance, prepared, _ = reasoner_with_transport(monkeypatch)
    original = instance.client._transport
    calls, original_rejected, applied = [], [], []
    checkpoint = CheckpointSpy()
    async def source_checkpoints(*args, **kwargs): return checkpoint
    monkeypatch.setattr(instance, '_source_checkpoints', source_checkpoints)
    async def provider(request):
        if request.url.path.endswith('/show'): return await original.handle_async_request(request)
        payload = json.loads(request.content)
        fields = payload['format']['properties']
        if 'scope_repairs_by_device' in fields:
            calls.append(('repair', deepcopy(payload)))
            values = {}
            for owner, item in fields['scope_repairs_by_device']['properties'].items():
                values[owner] = {idx: {'network_scope': None if mode == 'unknown' else 'scope_' + idx, 'rationale': 'Model-authored proposal or explicit gap.'} for idx in item['properties']}
            applied.append(deepcopy(values))
            return response({'scope_repairs_by_device': values})
        if 'port_groups_by_device' not in fields:
            return await original.handle_async_request(request)
        context = effective_reference_context(payload['messages'])
        calls.append(('groups', deepcopy(payload)))
        owners = context['device_ids_for_this_stage']
        groups = {}
        for owner in owners:
            group = {key:value for key,value in intent(owner).items() if key != 'device_id'}
            group.update(count=1, technology='can', role='LOCAL', network_scope='conflict', parameters={}, field_references={})
            second = {**deepcopy(group), 'technology': 'lin'}
            groups[owner] = {'connections':[group, second], 'rationale':'Synthetic authored demand.'}
        if mode == 'ordinary_retry' and len([x for x in calls if x[0]=='groups']) == 1:
            groups.pop(owners[0])
        elif mode == 'ordinary_retry':
            for row in groups.values(): row['connections'][1]['network_scope']='separate'
        original_rejected.append(deepcopy(groups))
        return response({'port_groups_by_device':groups})
    instance.client._transport = httpx.MockTransport(provider)
    from backend.nis.engineering.goal_execution.progress import sink
    progress=[]; token=sink.set(progress.append)
    try:
        if mode == 'unknown':
            with pytest.raises(ValueError, match='Anschlussentscheidung offen'): run_reference(instance, prepared)
        else:
            with pytest.raises(StageCheckpointReached): run_reference(instance, prepared)
    finally:
        sink.reset(token)
    kinds=[x[0] for x in calls]
    if mode == 'ordinary_retry':
        assert kinds[:2] == ['groups','groups'] and 'repair' not in kinds
        assert calls[0][1]['format'] == calls[1][1]['format']
    else:
        assert kinds[:2] == ['groups','repair'] and applied
        assert all('scope_repairs_by_device' not in json.loads(body['message']['content']) or body['message']['content'] != json.dumps(original_rejected[0]) for _,body in checkpoint.saved)
        assert not any(json.loads(body['message']['content']).get('port_groups_by_device') == original_rejected[0] for _,body in checkpoint.saved)
        if mode == 'unknown': assert not any('scope_repairs_by_device' in json.loads(body['message']['content']) for _,body in checkpoint.saved)
        else:
            metadata=[row.get('metadata',{}) for row in progress]
            assert any(row.get('validation_status') == 'REJECTED' for row in metadata)
            saved_key, saved_body = checkpoint.saved[-1]
            saved_payload = checkpoint.paths[saved_key]
            assert 'scope_repairs_by_device' in saved_payload['format']['properties']
            raw = saved_body['message']['content']
            assert hashlib.sha256(raw.encode()).hexdigest() == hashlib.sha256(json.dumps({'scope_repairs_by_device':applied[-1]}).encode()).hexdigest()
            assert 'Model-authored proposal or explicit gap.' in raw
