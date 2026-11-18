"""Native count/parity proof only; creates no NIS model data or workflow state."""
from pathlib import Path
import hashlib
import json
import sys
import traceback
import urllib.request

root = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(root))
from backend.nis.agent.orchestration import host_tokenizer as h
from backend.nis.agent.orchestration import reference_token_budget as b

out = Path(__file__).resolve().parent
model = 'llama3.1:8b'
maximum = 131072
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

def http(endpoint, data=None):
    request = urllib.request.Request('http://127.0.0.1:11434/' + endpoint,
        data=None if data is None else json.dumps(data, ensure_ascii=False).encode('utf8'),
        headers={'Content-Type': 'application/json'})
    with opener.open(request, timeout=1200) as response:
        return json.load(response)

def save(name, value):
    (out / name).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf8')

def proof(messages):
    descriptor, _, _, _ = h._binding(model)
    return h.count_chat({'model': model, 'messages': messages, 'think': False,
        'descriptor': descriptor, 'contract_source_sha256': b.contract_source_hash()})

def parity(messages, label):
    before = proof(messages)
    request = {'model': model, 'messages': messages, 'think': False, 'stream': False,
        'truncate': False, 'shift': False,
        'options': {'num_ctx': maximum, 'num_predict': 1, 'temperature': 0}}
    response = http('api/chat', request)
    after = proof(messages)
    result = {'label': label, 'proof': before, 'proof_after': after,
        'response': response, 'request_sha256': b.digest(messages),
        'input_utf8_bytes': sum(len(row['content'].encode('utf8')) for row in messages),
        'canonical_writes': False, 'semantic_engineering_acceptance': False,
        'pass': before == after and response.get('model') == model
            and response.get('done') is True
            and response.get('prompt_eval_count') == before['input_tokens']}
    save('native-count-' + label + '.json', result)
    if not result['pass']:
        raise ValueError('Actual completion token count differs from bound proof: ' + label)
    print(json.dumps({'label': label, 'pass': True,
        'input_tokens': before['input_tokens'], 'input_utf8_bytes': result['input_utf8_bytes']}), flush=True)
    return result

try:
    loaded = http('api/ps').get('models', [])
    if loaded and (len(loaded) != 1 or loaded[0].get('name') != model):
        raise RuntimeError('Another loaded model is protected; no switch attempted')
    small = [{'role': 'system', 'content': 'Exact native text-only token parity. Preserve whitespace.\n'},
             {'role': 'user', 'content': '  Original µ source\n/~\nReply with one letter.  '}]
    # The normal configured NIS model may be loaded through render-only mode
    # only after the read-only check found no other loaded model.
    rendered = http('api/chat', b.native_render_request(model, small, maximum))
    b.native_rendered_prompt(rendered, model, small)
    parity(small, 'small')
    original = out / 'failed-reference-context.json'
    content = original.read_text(encoding='utf8')
    full = [{'role': 'system', 'content': 'Token-count parity only; no model adoption or engineering decision.\n'},
            {'role': 'user', 'content': content}]
    try:
        from backend.nis.agent.orchestration.local_reasoner import _reference_context_window
        _reference_context_window(full, maximum)
    except ValueError:
        pass
    else:
        raise AssertionError('Probe must exercise the original byte overflow')
    result = parity(full, 'complete-failed-context')
    assert result['proof']['input_tokens'] + 8192 + 2048 <= maximum
    save('native-count-summary.json', {'pass': True, 'model': model,
        'maximum': maximum, 'source_context_sha256': hashlib.sha256(original.read_bytes()).hexdigest(),
        'source_bytes': original.stat().st_size, 'full_input_tokens': result['proof']['input_tokens'],
        'output_reserve': 8192, 'framing_reserve': 2048,
        'model_switch': False, 'source_shortened': False, 'canonical_writes': False,
        'nine_stage_acceptance': False})
except Exception as error:
    save('native-count-failure.json', {'error': str(error), 'traceback': traceback.format_exc()})
    raise
