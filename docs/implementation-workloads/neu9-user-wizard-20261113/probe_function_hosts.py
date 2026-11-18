"""Native function-stage regression, not checkpoint adoption or wizard E2E."""
from pathlib import Path
import ast
import asyncio
from copy import deepcopy
import hashlib
import json
import re
import sys
import traceback

root = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(root))
import httpx
from jsonschema import Draft202012Validator
from backend.nis.agent.orchestration import local_reasoner as r
from backend.nis.agent.orchestration import project_intake as i
from backend.nis.agent.orchestration.reference_token_budget import ReferenceTokenBudget, native_render_request, native_rendered_prompt
from backend.nis.engineering.communication.device_communication import FUNCTIONAL_DEVICE_REASONING_RULES
from backend.nis.engineering.structure.spatial_architecture import REASONING_RULES

evidence_root = Path(__file__).resolve().parent
out = evidence_root / 'native-function-explicit-selection'
out.mkdir(exist_ok=True)
original_path = evidence_root / 'failed-reference-context.json'
original_bytes = original_path.read_bytes()
assert hashlib.sha256(original_bytes).hexdigest() == '91119e543b372c9e8a6059fa22b6db1c1cc10a1e83eeab73cd8a94fe6fc34408'
context = json.loads(original_bytes)
source = context['original_source']
facts = deepcopy(context['original_facts'])
function_ids = [row['source_fact_id'] for row in context['current_candidate']['functions']]
assert len(function_ids) == 9 and len(set(function_ids)) == 9

def save(name, value):
    (out / name).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf8')

# Recover literal citations by the canonical fact hash, never by guessing a
# new quote. The original complete source and diagnostic remain unchanged.
lines = source.splitlines(keepends=True)
for fact_id in function_ids:
    fact = facts[fact_id]
    candidates = {fact['name']}
    for index, line in enumerate(lines):
        if fact['name'] not in line:
            continue
        for start in range(max(0, index - 12), index + 1):
            for end in range(index + 1, min(len(lines), index + 14) + 1):
                literal = ''.join(lines[start:end])
                candidates.update((literal, literal.strip()))
        candidates.add(re.sub(r'^\s*[-*]\s+', '', line).strip())
    matches = []
    for quote in candidates:
        if quote not in source:
            continue
        row = {**fact, 'source_quote': quote}
        if 'F' + hashlib.sha256(i.document_fact_identity(row).encode('utf8')).hexdigest()[:12] == fact_id:
            matches.append(quote)
    assert len(matches) == 1, (fact_id, fact['name'], len(matches))
    fact['source_quote'] = matches[0]
save('function-source-citations.json', {key: facts[key] for key in function_ids})

catalog = deepcopy(context['registered_catalogs'])
fact_map = {key: i.document_fact_identity(fact) if 'source_quote' in fact else key
            for key, fact in facts.items()}
catalog['source_function_assignments'] = {fact_map.get(key, key): value
    for key, value in catalog.get('source_function_assignments', {}).items()}
prepared = {'facts': facts, 'fact_id_map': fact_map, 'catalog': catalog,
    'reference_sources': deepcopy(context['reference_sources']),
    'source_evidence': {'source_text': source, 'function_assignments': {}}}
current = deepcopy(context['current_candidate'])
assert context['known_communication'] == []
current['communication'] = []  # The original wire projects this separate empty list.
# The rejected functions are retained in the original evidence, not accepted
# as a model checkpoint. Only this isolated stage input resets those decisions.
current['functions'], current['functional_dependencies'] = [], []
inventory_before = deepcopy(current['devices'])
assert len(inventory_before) == 251

# Reuse the actual production policy and prompt expression, not a duplicate
# simplified system prompt. These AST expressions are trusted repository code;
# document/model text is data and is never evaluated.
tree = ast.parse(Path(r.__file__).read_text(encoding='utf8'))
method = next(node for node in ast.walk(tree) if isinstance(node, ast.AsyncFunctionDef)
              and node.name == 'plan_reference_design')
system_expression = next(node.value for node in method.body if isinstance(node, ast.Assign)
    and any(isinstance(target, ast.Name) and target.id == 'system' for target in node.targets))
infer = next(node for node in ast.walk(method) if isinstance(node, ast.AsyncFunctionDef) and node.name == 'infer')
prompt_expression = next(node.value for node in ast.walk(infer) if isinstance(node, ast.Assign)
    and any(isinstance(target, ast.Name) and target.id == 'prompt' for target in node.targets))
namespace = {**vars(r), 'FUNCTIONAL_DEVICE_REASONING_RULES': FUNCTIONAL_DEVICE_REASONING_RULES,
             'REASONING_RULES': REASONING_RULES}
system = eval(compile(ast.Expression(system_expression), r.__file__, 'eval'), namespace)
implementation = {str(Path(module.__file__).relative_to(root)): hashlib.sha256(
    Path(module.__file__).read_bytes().replace(b'\r\n', b'\n')).hexdigest() for module in (r, i)}

async def main():
    async with httpx.AsyncClient(timeout=1200, trust_env=False) as client:
        url = 'http://127.0.0.1:11434/api/chat'
        model, maximum = 'llama3.1:8b', 131072
        budget = ReferenceTokenBudget(client, url, model, maximum)
        await budget._descriptor()
        loaded = (await client.get(budget.api_root + '/api/ps')).json().get('models', [])
        if loaded and (len(loaded) != 1 or loaded[0].get('name') != model):
            raise RuntimeError('Another loaded model is protected; no switch attempted')
        history, previous = [], None
        calls = []
        for start in range(0, len(function_ids), 4):
            selected = tuple(function_ids[start:start + 4])
            environment = {**namespace, 'content': deepcopy(context), 'current': current,
                'prepared': prepared, 'stage_candidate': {key: value for key, value in current.items() if key != 'communication'}, 'stage_catalog': catalog,
                'feedback': None, 'stage': 'Atomare und zusammengesetzte Funktionen',
                'producer_ids': (), 'port_ids': (), 'device_ids': (), 'function_ids': selected,
                'inventory_target': None, 'derivation_fact_ids': None,
                'allowed': {'functions', 'functional_dependencies'}, 'inventory_stage': False,
                'port_intent': False, 'port_groups': False, 'inventory_closed': False}
            prompt = eval(compile(ast.Expression(prompt_expression), r.__file__, 'eval'), environment)
            messages, _, _ = await budget.select(r._reference_context_messages,
                history, previous, prompt, system, maximum)
            if not loaded:
                response = await client.post(url, json=native_render_request(model, messages, maximum))
                response.raise_for_status()
                native_rendered_prompt(response.json(), model, messages)
                loaded = [{'name': model}]
            await budget.admit(messages)
            schema = r._reference_schema_for_stage(prepared, {'functions', 'functional_dependencies'},
                function_ids=selected, existing_devices=current['devices'])
            payload = {'model': model, 'messages': messages, 'format': schema, 'think': False,
                'stream': True, 'keep_alive': '10m',
                'options': {'temperature': 0, 'num_predict': 8192, 'num_ctx': maximum}}
            save(f'native-function-stage-{start // 4 + 1}-request.json', payload)
            last_report = [0.0]
            observations = []
            def report(progress):
                observations.append(progress)
                if progress['elapsed_seconds'] - last_report[0] >= 60 or progress['request_state'] == 'RECEIVED':
                    print(json.dumps({'group': start // 4 + 1, **progress}), flush=True)
                    last_report[0] = progress['elapsed_seconds']
                    save(f'native-function-stage-{start // 4 + 1}-live-progress.json', progress)
            body = await r._reference_stream_response(client, url, payload,
                report)
            save(f'native-function-stage-{start // 4 + 1}-original.json', body)
            save(f'native-function-stage-{start // 4 + 1}-observations.json', observations)
            assert body.get('done') is True and body.get('done_reason') != 'length'
            await budget.verify_response(messages, body)
            decoded = i.document_response_json(body['message']['content'])
            Draft202012Validator(schema).validate(decoded)
            assert decoded.get('functions', []) == []
            decoded['functions'] = r._reference_expand_selected_functions(
                decoded.pop('functions_by_fact'), selected)
            result = i.ReferenceDesignProposal.model_validate(decoded).model_dump(mode='json')
            i.validate_reference_function_hosts(result['functions'], current['devices'], prepared)
            for function in result['functions']:
                if function['realization'] == 'ATOMIC':
                    fact = facts[function['source_fact_id']]
                    expected = 'GATEWAY' if fact['source_context'] == ['11. Zentrales Gateway'] else 'CONTROLLER'
                    by_id = {row['id']: row for row in current['devices']}
                    assert {by_id[key]['kind'] for key in function['executor_device_ids']} == {expected}, {
                        'source_function': fact['name'], 'expected': expected, 'native_decision': function}
            assert all(not result[field] for field in result
                if field not in {'functions', 'functional_dependencies', 'unresolved'})
            assert not result['unresolved'], result['unresolved']
            current['functions'].extend(result['functions'])
            current['functional_dependencies'].extend(result['functional_dependencies'])
            i._reference_acyclic({row['source_fact_id']: row['realized_by_fact_ids']
                                 for row in current['functions']}, 'Funktionsabdeckung')
            calls.append({'selected_fact_ids': list(selected), 'proof': budget.evidence(messages),
                'prompt_eval_count': body.get('prompt_eval_count'), 'model': body.get('model')})
            history = [*messages, {'role': 'assistant', 'content': body['message']['content']}]
            previous = deepcopy(prompt)
            print(json.dumps({'native_function_groups': len(calls),
                              'functions_received': len(current['functions'])}), flush=True)
        assert current['devices'] == inventory_before
        functions = {row['source_fact_id']: row for row in current['functions']}
        assert set(functions) == set(function_ids)
        devices = {row['id']: row for row in current['devices']}
        def leaves(key):
            row = functions[key]
            return set(row['executor_device_ids']) if row['realization'] == 'ATOMIC' else set().union(
                *(leaves(child) for child in row['realized_by_fact_ids']))
        rows = []
        for key in function_ids:
            expected = 'GATEWAY' if facts[key]['source_context'] == ['11. Zentrales Gateway'] else 'CONTROLLER'
            owners = leaves(key)
            rows.append({'source_fact_id': key, 'name': facts[key]['name'], 'expected_kind': expected,
                         'executors': [{'id': owner, 'name': devices[owner]['name'],
                                        'kind': devices[owner]['kind']} for owner in sorted(owners)]})
            assert owners and {devices[owner]['kind'] for owner in owners} == {expected}, rows[-1]
        save('native-function-host-verification.json', {'pass': True, 'calls': calls,
            'functions': current['functions'], 'source_host_review': rows,
            'source_context_sha256': hashlib.sha256(original_bytes).hexdigest(),
            'implementation': implementation, 'inventory_unchanged': True, 'canonical_writes': False,
            'full_reference_adoption': False, 'actual_neu9_completion': False})
        print(json.dumps({'pass': True, 'functions': len(rows), 'canonical_writes': False}))

try:
    asyncio.run(main())
except Exception as error:
    save('native-function-host-failure.json', {'error': str(error), 'traceback': traceback.format_exc()})
    raise
