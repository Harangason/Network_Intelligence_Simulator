"""Freeze the genuine complete-gate registry failure; preserve foreign documents."""
from pathlib import Path
import hashlib
import json
import shutil

out = Path(__file__).resolve().parent
root = out.parents[2]
gate = root / 'backend/test-output/release-gates/delivery-4295a17f3b6f/56374cec562e'
receipt = json.loads((gate / 'receipt.json').read_text())
assert receipt['status'] == 'FAIL'
assert any(row['name'] == 'backend-tests' and row['exit_code'] != 0 for row in receipt['checks'])
def ev(path):
    return {'path': str(path.resolve()), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
before = out / 'structure-registration-20261116-before.csv'
source = root / 'docs/migrations/structure_mapping.csv'
if not before.exists():
    shutil.copyfile(source, before)
assert ev(before)['sha256'] == ev(source)['sha256']
documents = ['docs/KONZEPT_PROJEKTWISSEN_RAG_2026-11-16.md',
             'docs/PRUEFANWEISUNG_HOMOLOGATION_WISSENSBASIS_NIS_EIP_2026-11-16.md']
work = {
    'goal_id': 'neu9-canonical-structure-registration-20261116', 'kind': 'repair',
    'repository': str(root), 'modify_code': True, 'allow_repair': True, 'status': 'PLANNING',
    'revision_before': {'docs/migrations/structure_mapping.csv': ev(source)['sha256']},
    'before': [ev(before)], 'protected_foreign_documents': [ev(root / p) for p in documents],
    'required_outcomes': ['new_documents_registered', 'prior_transitions_and_foreign_documents_preserved',
                          'complete_gate_pass_and_exact_delivery'],
    'validation_requirements': ['canonical_generator', 'targeted_structure_suite', 'complete_release_gate'],
    'repair': {
        'owner': 'PROJECT_PRODUCT', 'finding_ids': ['missing-nov16-documents-in-canonical-structure-registry'],
        'root_cause': 'Two independently authored documentation files existed before the gate, but the canonical derived CSV was not reconciled. The full structure coverage guard correctly reports both missing paths. Application/native decoder tests passed.',
        'first_failing_layer': 'Canonical structure mapping metadata coverage',
        'reproduction': 'Complete frozen release gate terminal FAIL: sole failure test_structure_completion.py::test_mapping_covers_current_application_and_every_transition.22957PASS,56subtests,2skip. Read-only inventory difference returns exactly the two protected documents.',
        'evidence': [ev(gate / 'receipt.json'), ev(gate / 'backend-tests.log')],
        'affected_files': ['docs/migrations/structure_mapping.csv'],
        'affected_services': ['Canonical structure inventory/migration registry'],
        'required_fix': 'Run existing scripts/migrations/structure_mapping.py after this gate is terminal; retain all existing transition tuples and protect document bytes. No assertion or inventory exclusion change.',
        'acceptance_criteria': ['Inventory subset covered by canonical CSV',
            'All prior source/target/action tuples retained', 'Protected foreign documents unchanged',
            'Full structure regression passes before another gate'],
        'targeted_tests': ['backend/tests/test_structure_completion.py',
                          'backend/tests/test_structure_architecture.py',
                          'backend/tests/test_structure_consolidation.py'],
        'weaken_assertions_to_pass': False},
    'delivery': {'decision': 'YES', 'authorization': 'Standing verified NIS delivery; no production change before full PASS'},
    'remaining_findings': ['Actual neu9 all9workflow and ALLsimulation still open']}
(out / 'structure-registration-20261116-workload.json').write_text(
    json.dumps(work, ensure_ascii=False, indent=2), encoding='utf8')
print(json.dumps({'terminal_gate': receipt['status'], 'protected_documents': len(documents)}))
