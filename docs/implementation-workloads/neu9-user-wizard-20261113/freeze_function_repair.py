"""Freeze scoped repair evidence, including the newly added regression file."""
from pathlib import Path
import difflib
import hashlib
import json
import xml.etree.ElementTree as ET

out = Path(__file__).resolve().parent
root = out.parents[2]
path = out / 'function-repair-workload.json'
workload = json.loads(path.read_text(encoding='utf8'))

def ref(target):
    return {'path': str(target), 'sha256': hashlib.sha256(target.read_bytes()).hexdigest()}

workload['files_changed'] = list(workload['revision_before'])
workload['after'] = []
diffs = []
for name in workload['files_changed']:
    before = out / 'function-repair-before' / name
    after = out / 'function-repair-after' / name
    after.parent.mkdir(parents=True, exist_ok=True)
    after.write_bytes((root / name).read_bytes())
    workload['after'].append(ref(after))
    diffs.extend(difflib.unified_diff(
        before.read_text(encoding='utf8').splitlines(keepends=True) if before.exists() else [],
        after.read_text(encoding='utf8').splitlines(keepends=True),
        fromfile='before/' + name, tofile='after/' + name))
patch = out / 'function-repair.diff'
patch.write_text(''.join(diffs), encoding='utf8')
workload['diff'] = [ref(patch)]
test_names = ('function-selection-explicit-initial.xml', 'function-selection-all-reference.xml')
for name in test_names:
    suite = ET.parse(out / name).getroot()
    assert all(int(row.get('failures', '0')) == int(row.get('errors', '0')) == 0
               for row in suite.iter('testsuite')), name
tests = [ref(out / name) for name in test_names]
workload['validations']['negative_and_positive_stage_regressions'] = {
    'status': 'PASSED', 'evidence': tests}
workload['validations']['full_context_retention'] = {
    'status': 'PASSED', 'evidence': tests[1:]}
workload['outcomes']['canonical_function_host_check_before_ports'] = {
    'status': 'PASSED', 'evidence': tests}
workload['outcomes']['source_bound_native_function_context'] = {
    'status': 'PASSED', 'evidence': tests[1:]}
workload['status'] = 'VALIDATING'
workload['completion_status'] = 'LOCAL_REGRESSIONS_PASS_NATIVE_MODEL_DECISION_RELEASE_UI_AND_ACTUAL_WIZARD_PENDING'
workload['technical_bindings'] = {
    'identity_scope': 'Existing source fact IDs, document system scope, canonical device IDs and confirmed assignment map; no new identity store.',
    'permissions': 'Existing project-scoped document review/proposal routes and apply authorization are unchanged.',
    'sources_revision': 'Literal original source facts remain alongside full context; current source/request revision validation stays in final review.',
    'commands_conflicts_audit': 'No new command or write path; existing proposal/review/apply, idempotency and audit remain authoritative.',
    'unknown_errors': 'Invalid hosts fail before dependent port planning; unknown or unconfirmed owners remain review decisions.',
    'persistence_migration': 'No schema or persistence change; canonical confirmed assignments reused. Gateway UI selector does not alter device counts.',
    'operations_recovery': 'Exact tested image delivery and rollback follow the canonical release script; no shared model service restart.'}
path.write_text(json.dumps(workload, ensure_ascii=False, indent=2), encoding='utf8')
print(json.dumps({'files_frozen': len(workload['after']), 'completion': workload['completion_status']}))
