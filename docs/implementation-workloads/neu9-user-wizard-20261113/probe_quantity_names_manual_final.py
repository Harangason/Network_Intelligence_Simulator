"""Native quantity-slot name regression; original context, no canonical writes."""
from pathlib import Path
import ast
import asyncio
from copy import deepcopy
import hashlib
import json
import sys
import traceback

root = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(root))
out = Path(__file__).resolve().parent / 'native-quantity-names-manual-final-20261116'
out.mkdir(exist_ok=True)
# Reuse the existing operator's exact source-citation/context reconstruction.
# Execute only trusted module setup, before its main or try block, into a new
# namespace and evidence directory; never overwrite the previous native proof.
original_probe = Path(__file__).with_name('probe_function_hosts_qwen_trial.py')
source = original_probe.read_text(encoding='utf8').replace(
    "out = evidence_root / 'native-function-qwen35-trial'",
    "out = evidence_root / 'native-quantity-names-manual-final-20261116'")
tree = ast.parse(source)
prefix = []
for node in tree.body:
    if isinstance(node, ast.AsyncFunctionDef) and node.name == 'main':
        break
    prefix.append(node)
ns = {'__file__': str(original_probe), '__name__': 'isolated_inventory_operator'}
exec(compile(ast.Module(body=prefix, type_ignores=[]), str(original_probe), 'exec'), ns)
r, i = ns['r'], ns['i']
prepared, context, catalog = ns['prepared'], ns['context'], ns['catalog']
save = ns['save']
# Recover only exact original count citations by their canonical fact hashes.
source = context['original_source']
lines = source.splitlines(keepends=True)
for identity, fact in prepared['facts'].items():
    if fact['kind'] != 'INSTANCE':
        continue
    candidates = {fact['name']}
    for index, line in enumerate(lines):
        if fact['name'] not in line:
            continue
        for start in range(max(0, index - 12), index + 1):
            for end in range(index + 1, min(len(lines), index + 14) + 1):
                literal = ''.join(lines[start:end])
                candidates.update((literal, literal.strip()))
        candidates.add(__import__('re').sub(r'^\s*[-*]\s+', '', line).strip())
    matches = [quote for quote in candidates if quote in source and
        'F' + hashlib.sha256(i.document_fact_identity({**fact, 'source_quote': quote}).encode('utf8')).hexdigest()[:12] == identity]
    assert len(matches) == 1, (identity, fact['name'], len(matches))
    fact['source_quote'] = matches[0]
    prepared['fact_id_map'][identity] = i.document_fact_identity(fact)
# Historical diagnostic presentation stripped source quotes from catalog rows.
# Restore only their proven count-fact binding from the preserved candidate IDs;
# this isolated stage input is never adopted into the actual user project.
by_name = {row['name']: row for row in context['current_candidate']['devices']}
for row in catalog['source_devices']:
    declared = by_name[row['name']]
    ids = [key for key in declared['source_fact_ids'] if prepared['facts'][key]['kind'] == 'INSTANCE']
    assert len(ids) == 1
    fact = prepared['facts'][ids[0]]
    row['evidence'] = {'source_quote': fact['source_quote'], 'source_context': fact.get('source_context', [])}
fact_id, fact = next((key, fact) for key, fact in prepared['facts'].items()
    if fact['kind'] == 'INSTANCE' and fact['role'] == 'CONTROLLER')
names = [row['name'] for row in catalog['source_devices'] if row['evidence']['source_quote'] == fact['source_quote']][:8]
assert len(names) == 8 and fact['quantity'] == 50
assert i.reference_inventory_source_names(prepared, fact_id) == []
target = dict(fact_id=fact_id, member=None, names=names, minimum_rows=8, max_rows=8, proposed_names=True)
current = {key: [] for key in context['current_candidate']}
current['communication'] = []
current['devices'], compilation = r._reference_declared_instances(prepared, prepared['facts'])
assert len(current['devices']) == 1 and current['devices'][0]['kind'] == 'GATEWAY'
known = deepcopy(current['devices'])
environment = {**ns['namespace'], 'content': deepcopy(context), 'current': current,
    'prepared': prepared, 'stage_candidate': {key: value for key, value in current.items() if key != 'communication'},
    'stage_catalog': catalog, 'feedback': None, 'stage': 'Physisches Quelleninventar',
    'producer_ids': (), 'port_ids': (), 'device_ids': (), 'function_ids': (),
    'inventory_target': target, 'derivation_fact_ids': None, 'allowed': {'devices'},
    'inventory_stage': True, 'port_intent': False, 'port_groups': False, 'inventory_closed': False}
prompt = eval(compile(ast.Expression(ns['prompt_expression']), r.__file__, 'eval'), environment)
save('recovered-count-evidence.json', {key: fact for key, fact in prepared['facts'].items() if fact['kind'] == 'INSTANCE'})


async def main():
    import httpx
    from jsonschema import Draft202012Validator
    from backend.nis.agent.orchestration.reference_token_budget import ReferenceTokenBudget
    async with httpx.AsyncClient(timeout=1200, trust_env=False) as client:
        url, model, maximum = 'http://127.0.0.1:11434/api/chat', 'qwen3.5:9b', 131072
        budget = ReferenceTokenBudget(client, url, model, maximum)
        loaded = (await client.get('http://127.0.0.1:11434/api/ps')).json().get('models', [])
        if loaded and (len(loaded) != 1 or loaded[0].get('name') != model):
            raise RuntimeError('Another loaded model is protected; no switch attempted')
        messages, _, _ = await budget.select(r._reference_context_messages,
            [], None, prompt, ns['system'], maximum)
        schema = r._reference_schema_for_stage(prepared, {'devices'}, inventory_target=target, existing_devices=known)
        schema, codec = r._reference_compact_inventory_schema(schema)
        payload = {'model': model, 'messages': messages, 'format': schema, 'think': False,
            'stream': True, 'keep_alive': '10m', 'options': {'temperature': 0,
            'num_predict': 8192, 'num_ctx': await budget.admit(messages)}}
        save('request.json', payload)
        report_time = [0]
        def report(row):
            if row['elapsed_seconds'] - report_time[0] >= 45 or row['request_state'] == 'RECEIVED':
                print(json.dumps(row), flush=True)
                save('live-progress.json', row)
                report_time[0] = row['elapsed_seconds']
        body = await r._reference_stream_response(client, url, payload, report)
        save('original-response.json', body)
        assert body.get('done') is True and body.get('done_reason') != 'length'
        await budget.verify_response(messages, body)
        decoded = i.document_response_json(body['message']['content'])
        Draft202012Validator(schema).validate(decoded)
        complete = decoded.pop('inventory_complete')
        choices = decoded.pop('inventory_choices')
        decoded['devices'] = r._reference_expand_inventory_choices(known, choices,
            inventory_target=target, inventory_codec=codec)
        result = i.ReferenceDesignProposal.model_validate(decoded).model_dump(mode='json')
        devices = r._reference_scoped_inventory_delta(known, result['devices'],
            inventory_target=target)
        merged = r._reference_merge_inventory_devices(known, devices, target, prepared['facts'])
        assert len(merged) == 9 and merged[0] == known[0]
        assert len(devices) == 8 and len({row['name'].casefold() for row in devices}) == 8
        assert not {row['name'] for row in devices} & set(names)
        assert all('**' not in row['name'] and '50' not in row['name'] for row in devices)
        assert all(row['kind'] == 'CONTROLLER' and row['quantity'] == 1 for row in devices)
        assert all(row['purpose'] is None or len(row['purpose']) <= 240 for row in devices)
        assert not result['unresolved'], result['unresolved']
        save('verification.json', {'pass': True, 'devices': devices, 'original_gateway_preserved': True,
            'inventory_complete': complete, 'native_model': body['model'],
            'eval_count': body.get('eval_count'), 'prompt_eval_count': body.get('prompt_eval_count'),
            'exact_token_admission': budget.evidence(messages),
            'source_context_sha256': hashlib.sha256(ns['original_bytes']).hexdigest(),
            'context_scope': 'Complete retained historical original-source context; latest78-fact UI rerun still required',
            'local_reasoner_sha256': hashlib.sha256(Path(r.__file__).read_bytes()).hexdigest(),
            'project_intake_sha256': hashlib.sha256(Path(i.__file__).read_bytes()).hexdigest(),
            'canonical_writes': False, 'actual_neu9_complete': False})
        print(json.dumps({'pass': True, 'devices': len(devices), 'canonical_writes': False}), flush=True)


try:
    asyncio.run(main())
except Exception as error:
    save('failure.json', {'type': type(error).__name__, 'error': str(error),
                         'traceback': traceback.format_exc(), 'canonical_writes': False})
    raise
