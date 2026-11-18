"""Exercise the actual NIS token bridge on an isolated, temporary loopback port."""
from pathlib import Path
import asyncio
import json
import sys
import threading
from http.server import ThreadingHTTPServer

root = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(root))
import httpx
import host_metrics_bridge
from backend.nis.agent.orchestration.reference_token_budget import ReferenceTokenBudget

out = Path(__file__).resolve().parent
server = ThreadingHTTPServer(('127.0.0.1', 13503), host_metrics_bridge.MetricsHandler)
thread = threading.Thread(target=server.serve_forever, daemon=True)
thread.start()

async def main():
    messages = [{'role': 'system', 'content': 'Token-count parity only; no model adoption or engineering decision.\n'},
                {'role': 'user', 'content': (out / 'failed-reference-context.json').read_text(encoding='utf8')}]
    async with httpx.AsyncClient(timeout=1200, trust_env=False) as client:
        budget = ReferenceTokenBudget(client, 'http://127.0.0.1:11434/api/chat', 'llama3.1:8b', 131072,
                                      bridge_url='http://127.0.0.1:13503/tokenize-chat')
        assert await budget.admit(messages) == 131072
        proof = budget.evidence(messages)
        assert proof is not None
        response = await client.post('http://127.0.0.1:11434/api/chat', json={
            'model': 'llama3.1:8b', 'messages': messages, 'think': False, 'stream': False,
            'truncate': False, 'shift': False,
            'options': {'num_ctx': 131072, 'num_predict': 1, 'temperature': 0}})
        response.raise_for_status()
        body = response.json()
        await budget.verify_response(messages, body)
        result = {'pass': True, 'proof': proof, 'response': body,
            'host_implementation': host_metrics_bridge.HOST_IMPLEMENTATION,
            'temporary_bridge_port': 13503, 'canonical_writes': False,
            'source_shortened': False, 'nine_stage_acceptance': False}
        (out / 'native-token-bridge.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')
        print(json.dumps({'pass': True, 'input_tokens': proof['input_tokens'],
                          'prompt_eval_count': body['prompt_eval_count']}), flush=True)

try:
    asyncio.run(main())
finally:
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)
