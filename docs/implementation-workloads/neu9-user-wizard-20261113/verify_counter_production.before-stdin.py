"""Read-only production identity and real configured token-admission check."""
from pathlib import Path
import json
import subprocess

out = Path(__file__).resolve().parent
receipt_path = Path('I:/PycharmProjects/My_first_Network_Simulator/backend/test-output/release-gates/delivery-9ec330afa98e/d26bc67919cb/receipt.json')
receipt = json.loads(receipt_path.read_text(encoding='utf8'))
assert receipt['status'] == 'PASS'
inspection = json.loads(subprocess.check_output(['docker', 'inspect', 'NetworkIS'], text=True))[0]
assert inspection['Image'] == receipt['image_id']
assert inspection['State']['Health']['Status'] == 'healthy'
code = r'''
import asyncio, hashlib, json
from pathlib import Path
import httpx
from backend.nis.agent.orchestration.reference_token_budget import ReferenceTokenBudget, native_render_request, native_rendered_prompt, contract_source_hash, HOST_SOURCE_HASH
async def main():
    path = Path('/app/var/runtime/diagnostics/reference-context/91119e543b372c9e8a6059fa22b6db1c1cc10a1e83eeab73cd8a94fe6fc34408.json')
    assert hashlib.sha256(path.read_bytes()).hexdigest() == path.stem
    messages = [{'role':'system','content':'Token-count parity only; no model adoption or engineering decision.\n'},
                {'role':'user','content':path.read_text(encoding='utf8')}]
    # This is the production image's actual implementation and own host bridge.
    async with httpx.AsyncClient(timeout=1200, trust_env=False) as client:
        url = 'http://host.docker.internal:11434/api/chat'
        budget = ReferenceTokenBudget(client,url,'llama3.1:8b',131072)
        descriptor = await budget._descriptor()
        loaded = (await client.get(budget.api_root+'/api/ps')).json().get('models',[])
        if loaded and (len(loaded)!=1 or loaded[0].get('name')!='llama3.1:8b'):
            raise RuntimeError('Another loaded model is protected; no model switch attempted')
        if not loaded:
            rendered = await client.post(url,json=native_render_request('llama3.1:8b',messages,131072))
            rendered.raise_for_status()
            native_rendered_prompt(rendered.json(),'llama3.1:8b',messages)
        assert await budget.admit(messages)==131072
        proof = budget.evidence(messages)
        assert proof is not None and proof['descriptor']==descriptor
        print(json.dumps({'status':'PASSED','proof':proof,'contract_source_sha256':contract_source_hash(),
            'host_source_sha256':HOST_SOURCE_HASH,'canonical_writes':False,'source_shortened':False,
            'nine_stage_acceptance':False},ensure_ascii=False))
asyncio.run(main())
'''
result = json.loads(subprocess.check_output(['docker', 'exec', 'NetworkIS', 'python', '-c', code], text=True, encoding='utf8'))
evidence = {'status': 'PASSED', 'receipt': str(receipt_path), 'image_id': inspection['Image'],
            'source_sha256': receipt['initial_source_sha256'], 'health': inspection['State']['Health']['Status'],
            'token_admission': result, 'actual_neu9_workflow': 'NOT_COMPLETED_FUNCTION_HOST_REPAIR_REQUIRED'}
(out / 'counter-production-verification.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding='utf8')
print(json.dumps({'status': evidence['status'], 'image_id': inspection['Image'],
                  'input_tokens': result['proof']['input_tokens'], 'neu9_complete': False}))
