"""Freeze the independently observed function-host defect after the prior gate."""
from pathlib import Path
import hashlib
import json

out = Path(__file__).resolve().parent
root = out.parents[2]
files = [
    'backend/nis/agent/orchestration/project_intake.py',
    'backend/nis/agent/orchestration/local_reasoner.py',
    'frontend/src/features/agent/ui/agent-chat-core.tsx',
    'backend/tests/test_reference_function_stage.py',
    'frontend/e2e/document-intake.spec.ts',
]
def ref(path):
    return {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
revisions, before = {}, []
for name in files:
    source = root / name
    revisions[name] = ref(source)['sha256'] if source.exists() else None
    if source.exists():
        target = out / 'function-repair-before' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            target.write_bytes(source.read_bytes())
        before.append(ref(target))
w = {
    'goal_id': 'neu9-function-host-stage-and-ui-20261113', 'kind': 'repair',
    'repository': str(root), 'modify_code': True, 'allow_repair': True,
    'status': 'PLANNING', 'revision_before': revisions, 'before': before,
    'requested_change': 'Continue the actual neu9 user wizard with correct function executors; do not feed invalid actuator hosts into physical planning.',
    'required_outcomes': ['canonical_function_host_check_before_ports', 'source_bound_native_function_context', 'gateway_function_host_in_complete_ui', 'native_function_host_verification', 'verified_production_delivery'],
    'validation_requirements': ['negative_and_positive_stage_regressions', 'full_context_retention', 'gateway_browser_review', 'actual_native_function_readback', 'full_release_gate', 'production_identity_and_function'],
    'outcomes': {}, 'validations': {}, 'files_changed': [],
    'constraints': ['No source/model/context weakening', 'No manual canonical model writes', 'Reuse final controller/gateway policy and review/apply', 'Do not count a gateway as an additional ECU', 'No product edits during the previous complete gate; it is now PASS and deployed'],
    'repair': {
        'owner': 'PROJECT_PRODUCT', 'finding_ids': ['neu9-invalid-native-function-hosts', 'gateway-missing-from-function-host-selector'],
        'root_cause': 'All nine internally accepted function decisions point to ACTUATOR97..100. The final validator already restricts executors to CONTROLLER/GATEWAY, but the native stage checks schema and cycles only; its schema does not bind eligible current executor IDs. Current-stage wire exposes function IDs without literal selected facts/eligible hosts. UI documentFunctionHosts uses the controller-only predicate and omits Gateway although the backend supports it.',
        'first_failing_layer': 'Native function-stage validation and current-stage selection; independently UI candidate filtering',
        'reproduction': 'Unchanged actual UI neu9 native reference run, retained complete context at first physical port planning. Nine invalid internal decisions decoded by role. Live UI offers fifty ECUs and no central Gateway.',
        'evidence': [ref(out / 'function-host-findings.json'), ref(out / 'failed-reference-context.json'), ref(out / 'context-failure-ui.txt')],
        'required_fix': 'Share the existing canonical executor policy between stage and final validation; constrain native choices to existing eligible hosts; expose complete literal selected source facts and host identities alongside unchanged full context. Include Gateway in function host UI only, preserving disjoint hardware counts.',
        'acceptance_criteria': ['Reject actuator, sensor, unknown and cross-profile hosts before port calls', 'Retain all original source and scope data', 'Allow controller and Gateway decisions and preserve confirmed assignments', 'Actual configured Llama correctly assigns the original source functions', 'Normal UI can select and adopt Gateway without adding an ECU'],
        'targeted_tests': ['backend/tests/test_reference_function_stage.py', 'backend/tests/test_reference_reasoner.py', 'backend/tests/test_reference_design.py', 'frontend/e2e/document-intake.spec.ts'],
        'weaken_assertions_to_pass': False,
    },
    'delivery': {'decision': 'YES', 'authorization': 'Explicit complete wizard/function repair request and standing AGENTS.md verified production delivery authorization', 'target': 'Canonical NetworkIS 13500/15050'},
    'remaining_findings': ['Actual raw neu9 reference planning/review/apply and all nine current persisted stages remain incomplete'],
}
p = out / 'function-repair-workload.json'
if p.exists():
    raise SystemExit('Existing workload retained; do not overwrite')
p.write_text(json.dumps(w, ensure_ascii=False, indent=2), encoding='utf8')
print(p)
