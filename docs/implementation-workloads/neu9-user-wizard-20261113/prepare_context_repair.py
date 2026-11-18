"""Freeze the observed native failure and the smallest product repair scope."""
from pathlib import Path
import hashlib
import json

root = Path(__file__).resolve().parents[3]
out = Path(__file__).resolve().parent
files = [
    'backend/nis/agent/orchestration/reference_token_budget.py',
    'backend/nis/agent/orchestration/host_tokenizer.py',
    'backend/tests/test_reference_token_budget.py',
    'backend/tests/test_host_tokenizer.py',
]
def evidence(path):
    return {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}

before = []
revisions = {}
for name in files:
    source = root / name
    revisions[name] = evidence(source)['sha256']
    target = out / 'context-repair-before' / name
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        target.write_bytes(source.read_bytes())
    before.append(evidence(target))
workload = {
    'goal_id': 'neu9-llama-native-token-admission-20261113',
    'kind': 'repair', 'repository': str(root), 'modify_code': True, 'allow_repair': True,
    'status': 'PLANNING', 'revision_before': revisions, 'before': before,
    'requested_change': 'Unblock the actual neu9 user wizard while preserving complete source, model, context maximum and normal review/apply.',
    'required_outcomes': ['strict_llama_token_admission', 'unchanged_source_and_guards', 'native_verified_count', 'verified_production_delivery'],
    'validation_requirements': ['targeted_regressions', 'native_render_and_count_parity', 'complete_failed_context_probe', 'full_release_gate', 'production_identity_and_function'],
    'outcomes': {}, 'validations': {}, 'files_changed': [],
    'constraints': ['No source truncation', 'No model switch', 'No context increase', 'No manual canonical model writes', 'Reuse existing identity-bound token bridge', 'Do not claim nine-stage success from this repair'],
    'repair': {
        'finding_ids': ['neu9-20261113-reference-context-overflow'],
        'owner': 'PROJECT_PRODUCT',
        'root_cause': 'The byte-bounded complete input needs 137474 while configured maximum is 131072. Existing exact native token admission accepts only the Qwen35 renderer; the configured llama3.1:8b cannot use it. All 251 devices and 9 functions are retained in the original diagnostic; no ports or canonical model were accepted.',
        'first_failing_layer': 'ReferenceTokenBudget admission before first physical port planning call',
        'reproduction': 'Real UI neu9 source intake, reviewed document adoption, explicit LIN25 clarification, native reference plan; normal terminal context guard error.',
        'evidence': [evidence(out / 'failed-reference-context.json'), evidence(out / 'context-failure-ui.txt')],
        'required_fix': 'Extend the existing native token proof to the verified Llama Go-template path using actual provider render-only output and loaded-worker token IDs. Bind model/template/worker/context/request identities before and after; unknown shapes and unavailable proof retain the byte fallback rejection.',
        'affected_files': files,
        'weaken_assertions_to_pass': False,
    },
    'delivery': {'decision': 'YES', 'authorization': 'Explicit user production delivery request and standing AGENTS.md authorization after full PASS', 'target': 'Canonical NetworkIS stack 13500/15050'},
    'remaining_findings': ['Actual neu9 reference review, canonical apply and full nine-stage workflow still incomplete'],
}
target = out / 'context-repair-workload.json'
if target.exists():
    raise SystemExit('Existing workload preserved; do not overwrite')
target.write_text(json.dumps(workload, ensure_ascii=False, indent=2), encoding='utf8')
print(target)
