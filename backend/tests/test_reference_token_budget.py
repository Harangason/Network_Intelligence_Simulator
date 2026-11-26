"""Strict optional tokenizer admission; no mocked Original acceptance."""
import asyncio
from copy import deepcopy
import hashlib
import json

import httpx
import pytest

from backend.nis.agent.orchestration import local_reasoner as r


def module():
    from backend.nis.agent.orchestration import reference_token_budget
    return reference_token_budget


def test_supported_renderer_preserves_internal_text_and_actual_nothink_suffix():
    b = module()
    messages = [{'role': 'system', 'content': '  Exact µ system\n'},
                {'role': 'user', 'content': '\nLiteral /~ source\ninside\n'},
                {'role': 'assistant', 'content': ' {"literal":false} '},
                {'role': 'user', 'content': 'Next\x1c'}]
    before = deepcopy(messages)
    assert b.render_supported_chat(messages) == (
        '<|im_start|>system\nExact µ system<|im_end|>\n'
        '<|im_start|>user\nLiteral /~ source\ninside<|im_end|>\n'
        '<|im_start|>assistant\n{"literal":false}<|im_end|>\n'
        '<|im_start|>user\nNext\x1c<|im_end|>\n'
        '<|im_start|>assistant\n<think>\n\n</think>\n\n')
    assert messages == before


@pytest.mark.parametrize('messages', [
    [], [None], [{'role': 'tool', 'content': 'x'}], [{'role': 'user', 'content': ['x']}],
    [{'role': 'user', 'content': 'x', 'images': ['x']}],
    [{'role': 'assistant', 'content': 'prefill'}],
    [{'role': 'assistant', 'content': 'x</think>hidden'}, {'role': 'user', 'content': 'x'}],
    [{'role': 'user', 'content': 'x', 'tool_calls': []}],
])
def test_unknown_message_shapes_never_receive_exact_admission(messages):
    with pytest.raises(ValueError):
        module().render_supported_chat(messages)


def test_original_byte_guard_is_unchanged():
    messages = [{'role': 'user', 'content': 'µ' * 100}]
    assert r._reference_context_window(messages, 10440) == 10440
    with pytest.raises(ValueError):
        r._reference_context_window(messages, 10439)


def test_unavailable_exact_count_keeps_complete_oversized_input_rejected():
    b = module()
    messages = [{'role': 'user', 'content': 'Original source\n' * 10000}]
    before = deepcopy(messages)
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(
                lambda request: httpx.Response(503))) as client:
            budget = b.ReferenceTokenBudget(client, 'http://127.0.0.1:11434/api/chat', 'authored:model', 131072)
            with pytest.raises(ValueError, match='keine Quelle gekürzt'):
                await budget.admit(messages)
    asyncio.run(run())
    assert messages == before


def native_fixture():
    b = module()
    show = {'template': '{{ .Prompt }}', 'modelfile': 'FROM /models/sha256-' + 'a' * 64
            + '\nRENDERER qwen3.5\nPARSER qwen3.5\n', 'details': {'family': 'qwen35'},
            'model_info': {'tokenizer.ggml.add_bos_token': False}}
    return {'version': '0.33.1'}, {'models': [{'name': 'test:small', 'digest': 'b' * 64}]}, show


def transport_for(messages, tokens, corrupt=None):
    b = module()
    version, tags, show = native_fixture()
    descriptor = b.model_descriptor('test:small', version, tags, show)
    proof = {'schema_version': 1, 'contract': b.CONTRACT,
        'host_source_sha256': b.HOST_SOURCE_HASH,
        'contract_source_sha256': b.contract_source_hash(), 'descriptor': descriptor,
        'worker_identity': 'c' * 64, 'worker_context': 131072,
        'request_sha256': b.digest(messages),
        'prompt_sha256': hashlib.sha256(b.render_supported_chat(messages).encode()).hexdigest(),
        'input_tokens': tokens}
    if corrupt:
        proof.update(corrupt)
    def handle(request):
        values = {'/api/version': version, '/api/tags': tags, '/api/show': show,
                  '/tokenize-chat': proof}
        if request.url.path == '/tokenize-chat':
            assert json.loads(request.content)['messages'] == messages
        return httpx.Response(200, json=values[request.url.path])
    return httpx.MockTransport(handle), proof


@pytest.mark.parametrize('endpoint', ['http://127.0.0.1:11434/api/chat', 'http://host.docker.internal:11436/api/chat'])
@pytest.mark.parametrize('tokens,allowed', [(120832, True), (120833, False)])
def test_exact_count_boundary_keeps_all_reserves_and_full_source(endpoint, tokens, allowed):
    messages = [{'role': 'user', 'content': 'Complete source µ\n' * 10000}]
    async def run():
        transport, proof = transport_for(messages, tokens)
        async with httpx.AsyncClient(transport=transport) as client:
            budget = module().ReferenceTokenBudget(client, endpoint, 'test:small', 131072)
            if allowed:
                assert await budget.admit(messages) == 131072
                await budget.verify_response(messages, {'model': 'test:small', 'prompt_eval_count': tokens})
                assert budget.evidence(messages) == proof
            else:
                with pytest.raises(ValueError, match='keine Quelle gekürzt'):
                    await budget.admit(messages)
    asyncio.run(run())


@pytest.mark.parametrize('corrupt', [
    {'request_sha256': '0' * 64}, {'prompt_sha256': '0' * 64}, {'worker_identity': ''},
    {'contract_source_sha256': '0' * 64}, {'contract': 'unknown'}, {'descriptor': {}},
    {'host_source_sha256': '0' * 64}, {'worker_context': 262144},
    {'input_tokens': True}, {'input_tokens': -1}, {'worker_context': 65536},
])
def test_unbound_native_counts_cannot_admit_any_source(corrupt):
    messages = [{'role': 'user', 'content': 'Full source\n' * 12000}]
    async def run():
        transport, _ = transport_for(messages, 40000, corrupt)
        async with httpx.AsyncClient(transport=transport) as client:
            budget = module().ReferenceTokenBudget(client, 'http://127.0.0.1:11434/api/chat', 'test:small', 131072)
            with pytest.raises(ValueError, match='keine Quelle gekürzt'):
                await budget.admit(messages)
    asyncio.run(run())


@pytest.mark.parametrize('change', ['worker', 'tokens', 'model'])
def test_postresponse_drift_is_rejected_before_acceptance(change):
    messages = [{'role': 'user', 'content': 'Full source\n' * 12000}]
    async def run():
        transport, proof = transport_for(messages, 40000)
        async with httpx.AsyncClient(transport=transport) as client:
            budget = module().ReferenceTokenBudget(client, 'http://127.0.0.1:11434/api/chat', 'test:small', 131072)
            await budget.admit(messages)
            body = {'model': 'test:small', 'prompt_eval_count': 40000}
            if change == 'worker':
                proof['worker_identity'] = 'd' * 64
            elif change == 'tokens':
                body['prompt_eval_count'] -= 1
            else:
                body['model'] = 'other:model'
            with pytest.raises(ValueError, match='Kein Entwurf übernommen'):
                await budget.verify_response(messages, body)
    asyncio.run(run())


@pytest.mark.parametrize('change', ['version', 'template', 'family', 'bos', 'system', 'adapter', 'digest'])
def test_unknown_model_configuration_cannot_claim_verified_renderer(change):
    version, tags, show = native_fixture()
    if change == 'version': version['version'] = '0.33.2'
    elif change == 'template': show['template'] = 'different'
    elif change == 'family': show['details']['family'] = 'other'
    elif change == 'bos': show['model_info']['tokenizer.ggml.add_bos_token'] = True
    elif change == 'system': show['system'] = 'extra hidden system text'
    elif change == 'adapter': show['modelfile'] += 'ADAPTER /other\n'
    else: tags['models'][0]['digest'] = 'unknown'
    with pytest.raises(ValueError):
        module().model_descriptor('test:small', version, tags, show)


def test_small_byte_bounded_requests_never_require_host_tokenizer():
    b = module()
    async def run():
        def forbidden(request):
            raise AssertionError('Unnecessary provider/host call')
        async with httpx.AsyncClient(transport=httpx.MockTransport(forbidden)) as client:
            budget = b.ReferenceTokenBudget(client, 'http://127.0.0.1:11434/api/chat', 'any:model', 131072)
            assert await budget.admit([{'role': 'user', 'content': 'Complete small source'}]) == 131072
    asyncio.run(run())


def llama_fixture(monkeypatch):
    b = module()
    template = 'authored exact Llama Go template'
    monkeypatch.setattr(b, 'LLAMA_TEMPLATE_SHA256', hashlib.sha256(template.encode()).hexdigest())
    show = {'template': template, 'modelfile': 'FROM /models/sha256-' + 'a' * 64 + '\n',
            'details': {'family': 'llama'}}
    return {'version': '0.33.1'}, {'models': [{'name': 'test:llama', 'digest': 'b' * 64}]}, show


@pytest.mark.parametrize('tokens,allowed', [(120832, True), (120833, False)])
def test_llama_native_render_count_keeps_complete_source_and_boundary(monkeypatch, tokens, allowed):
    b = module()
    version, tags, show = llama_fixture(monkeypatch)
    descriptor = b.model_descriptor('test:llama', version, tags, show)
    messages = [{'role': 'system', 'content': ' Exact system µ\n'},
                {'role': 'user', 'content': 'Complete unchanged source\n' * 10000}]
    before = deepcopy(messages)
    prompt = '<system>' + messages[0]['content'] + '<user>' + messages[1]['content'] + '<assistant>'
    proof = {'schema_version': 1, 'contract': b.LLAMA_CONTRACT,
        'host_source_sha256': b.HOST_SOURCE_HASH, 'contract_source_sha256': b.contract_source_hash(),
        'descriptor': descriptor, 'worker_identity': 'c' * 64, 'worker_context': 131072,
        'request_sha256': b.digest(messages), 'prompt_sha256': hashlib.sha256(prompt.encode()).hexdigest(),
        'input_tokens': tokens}
    calls = []
    def handle(request):
        calls.append(request.url.path)
        if request.url.path == '/api/chat':
            incoming = json.loads(request.content)
            assert incoming['messages'] == before
            assert incoming['_debug_render_only'] is True
            assert incoming['truncate'] is incoming['shift'] is False
            assert incoming['options'] == {'num_ctx': 131072, 'num_predict': 1}
            return httpx.Response(200, json={'model': 'test:llama',
                '_debug_info': {'rendered_template': prompt}})
        values = {'/api/version': version, '/api/tags': tags, '/api/show': show,
            '/api/ps': {'models': [{'name': 'test:llama', 'digest': 'b' * 64, 'context_length': 131072}]},
            '/tokenize-chat': proof}
        return httpx.Response(200, json=values[request.url.path])
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            budget = b.ReferenceTokenBudget(client, 'http://127.0.0.1:11434/api/chat', 'test:llama', 131072)
            if allowed:
                assert await budget.admit(messages) == 131072
                await budget.verify_response(messages, {'model': 'test:llama', 'prompt_eval_count': tokens})
                assert budget.evidence(messages) == proof
            else:
                with pytest.raises(ValueError, match='keine Quelle gekürzt'):
                    await budget.admit(messages)
    asyncio.run(run())
    assert messages == before and '/api/chat' in calls


@pytest.mark.parametrize('corrupt', ['template', 'renderer', 'parser', 'system', 'remote_host'])
def test_llama_unknown_or_hidden_configuration_cannot_use_native_count(monkeypatch, corrupt):
    version, tags, show = llama_fixture(monkeypatch)
    show[corrupt] = 'unverified'
    with pytest.raises(ValueError):
        module().model_descriptor('test:llama', version, tags, show)


@pytest.mark.parametrize('corrupt', ['missing_debug', 'cut_source', 'generated_text', 'generated_tokens', 'model', 'image'])
def test_native_render_only_proof_rejects_missing_or_changed_input(corrupt):
    messages = [{'role': 'user', 'content': 'Entire original source µ'}]
    body = {'model': 'test:llama', '_debug_info': {'rendered_template': 'Entire original source µ'}}
    if corrupt == 'missing_debug': body.pop('_debug_info')
    elif corrupt == 'cut_source': body['_debug_info']['rendered_template'] = 'Entire original source'
    elif corrupt == 'generated_text': body['message'] = {'content': 'unrequested generation'}
    elif corrupt == 'generated_tokens': body['eval_count'] = 1
    elif corrupt == 'model': body['model'] = 'different'
    else: body['_debug_info']['image_count'] = 1
    with pytest.raises(ValueError):
        module().native_rendered_prompt(body, 'test:llama', messages)


@pytest.mark.parametrize('loaded', [[], [{'name': 'other:model'}],
    [{'name': 'test:llama', 'digest': 'b' * 64, 'context_length': 65536}],
    [{'name': 'test:llama', 'digest': 'c' * 64, 'context_length': 131072}]])
def test_llama_missing_loaded_identity_never_renders_or_loads_model(monkeypatch, loaded):
    b = module()
    version, tags, show = llama_fixture(monkeypatch)
    def handle(request):
        assert request.url.path not in {'/api/chat', '/tokenize-chat'}
        values = {'/api/version': version, '/api/tags': tags, '/api/show': show,
                  '/api/ps': {'models': loaded}}
        return httpx.Response(200, json=values[request.url.path])
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            budget = b.ReferenceTokenBudget(client, 'http://127.0.0.1:11434/api/chat', 'test:llama', 131072)
            with pytest.raises(ValueError, match='keine Quelle gekürzt'):
                await budget.admit([{'role': 'user', 'content': 'Complete source\n' * 10000}])
    asyncio.run(run())


@pytest.mark.parametrize('endpoint,bridge', [
    ('http://127.0.0.1:11435/api/chat', 'http://127.0.0.1:11435/tokenize-chat'),
    ('http://remote.example:11436/api/chat', 'http://remote.example:11436/tokenize-chat'),
    ('http://host.docker.internal:11436/api/chat', 'http://127.0.0.1:13502/tokenize-chat'),
])
def test_tokenizer_adapter_rejects_wrong_port_remote_host_and_bridge_host(endpoint, bridge):
    budget = module().ReferenceTokenBudget(None, endpoint, 'test:small', 131072, bridge_url=bridge)
    assert budget.available is False


def test_tokenizer_adapter_uses_explicit_local_11436_destination():
    budget = module().ReferenceTokenBudget(None, 'http://host.docker.internal:11436/api/chat', 'test:small', 131072)
    assert budget.available is True
    assert budget.api_root == 'http://host.docker.internal:11436'
    assert budget.bridge_url == 'http://host.docker.internal:13502/tokenize-chat'
