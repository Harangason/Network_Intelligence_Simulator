"""Preserve original failure and freeze the narrow repair scope; no model writes."""
from pathlib import Path
import hashlib
import json

root = Path(__file__).resolve().parents[3]
out = Path(__file__).resolve().parent
digest = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
log = out / 'reference-output-limit-backend-original-20261116.log'
line = next(line for line in log.read_text(encoding='utf-8-sig').splitlines()
            if 'Native reference output truncated: ' in line)
failure = json.loads(line.split('Native reference output truncated: ', 1)[1])
assert failure['eval_count'] == 8192 and failure['done_reason'] == 'length'
assert hashlib.sha256(failure['response'].encode()).hexdigest() == failure['response_sha256']
response = out / 'reference-output-limit-native-original-20261116.json'
response.write_text(json.dumps(failure, ensure_ascii=False, indent=2), encoding='utf8')
files = ['backend/nis/agent/orchestration/local_reasoner.py',
         'backend/tests/test_reference_inventory_codec.py']
before = []
for name in files:
    target = out / 'purpose-repair-before' / name
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        target.write_bytes((root / name).read_bytes())
    assert digest(target) == digest(root / name)
    before.append({'path': str(target), 'sha256': digest(target)})
workload = {
    'goal_id': 'neu9-bounded-native-purpose-20261116', 'kind': 'repair',
    'repository': str(root), 'modify_code': True, 'allow_repair': True,
    'status': 'PLANNING', 'revision_before': {name: digest(root / name) for name in files},
    'before': before, 'required_outcomes': ['native_inventory_finishes_without_prose_loop',
        'original_sources_and_choices_preserved', 'complete_gate_and_exact_delivery',
        'actual_neu9_wizard_all_devices_functions_simulation'],
    'validation_requirements': ['targeted_reference_regression', 'native_original_context',
        'complete_release_gate', 'actual_ui_and_canonical_simulation'],
    'repair': {
        'owner': 'PROJECT_PRODUCT', 'finding_ids': ['neu9-purpose-output-repetition'],
        'root_cause': 'reference_model_output_schema removes positive string bounds; private stage restores rationale=240 but leaves nullable purpose unbounded. Native Qwen9 repeats unrelated status prose within first sensor purpose until8192tokens; complete review is blocked.',
        'first_failing_layer': 'Native reference physical inventory output schema',
        'reproduction': 'Actual original neu9 UI, complete15-section intake and78adopted facts, first8sensor inventory batch on approved Qwen9. done_reason=length, eval_count8192, prompt_eval_count17996; no partial adopted.',
        'evidence': [{'path': str(log), 'sha256': digest(log)},
                     {'path': str(response), 'sha256': digest(response)}],
        'affected_files': files, 'affected_services': ['LocalReasoner private reference decoder'],
        'required_fix': 'Reapply concise purpose string bound within existing bound_choices; preserve null, full original source, public schema and all source/identity/owner validators. No clipping or synthetic completion.',
        'acceptance_criteria': ['Repetitive overlength purpose rejected by native schema',
            'Null/concise purpose accepted; public500character bound unchanged',
            'Full eight-identity native response terminal and validated',
            'No source clipping, model switch, canonical injection or reduced acceptance'],
        'targeted_tests': ['backend/tests/test_reference_inventory_codec.py',
            'backend/tests/test_reference_inventory_batch.py', 'backend/tests/test_reference_design.py'],
        'weaken_assertions_to_pass': False},
    'delivery': {'decision': 'YES', 'authorization': 'User fix-until-PASS and standing exact tested delivery'},
    'remaining_findings': ['Actual neu9 all9workflow and ALLsimulation not complete']}
(out / 'purpose-repair-workload.json').write_text(json.dumps(workload, ensure_ascii=False, indent=2), encoding='utf8')
print(json.dumps({'failure_chars': len(failure['response']),
                  'repeated_phrase_count': failure['response'].count('Battery Status: indirekt beeinflussbar'),
                  'workload': 'purpose-repair-workload.json'}))
