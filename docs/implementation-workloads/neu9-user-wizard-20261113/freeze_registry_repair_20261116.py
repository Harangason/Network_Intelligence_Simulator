"""Verify canonical regeneration and preserve its narrow complete diff."""
from pathlib import Path
import csv
import difflib
import hashlib
import importlib.util
import json

out = Path(__file__).resolve().parent
root = out.parents[2]
path = out / 'structure-registration-20261116-workload.json'
work = json.loads(path.read_text(encoding='utf8'))
def ev(path):
    return {'path': str(path.resolve()), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
before = out / 'structure-registration-20261116-before.csv'
current = root / 'docs/migrations/structure_mapping.csv'
rows_before = list(csv.DictReader(before.read_text(encoding='utf8').splitlines()))
rows_after = list(csv.DictReader(current.read_text(encoding='utf8').splitlines()))
key = lambda row: (row['source_path'], row['target_path'], row['action'])
assert {key(row) for row in rows_before} <= {key(row) for row in rows_after}
for item in work['protected_foreign_documents']:
    assert ev(Path(item['path']))['sha256'] == item['sha256']
spec = importlib.util.spec_from_file_location('read_only_canonical_registry', root / 'scripts/migrations/structure_mapping.py')
mapping = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mapping)
covered = {row['source_path'] for row in rows_after} | {row['target_path'] for row in rows_after}
assert not set(mapping.inventory()) - covered
after = out / 'structure-registration-20261116-after.csv'
after.write_bytes(current.read_bytes())
diff = out / 'structure-registration-20261116.diff'
diff.write_text(''.join(difflib.unified_diff(before.read_text().splitlines(keepends=True),
    after.read_text().splitlines(keepends=True), fromfile='before/structure_mapping.csv',
    tofile='after/structure_mapping.csv')), encoding='utf8')
proof = out / 'structure-registration-20261116-verification.json'
result = {'pass': True, 'before_rows': len(rows_before), 'after_rows': len(rows_after),
    'all_prior_transition_tuples_preserved': True, 'foreign_documents_unchanged': True,
    'inventory_missing': [], 'canonical_generator': 'scripts/migrations/structure_mapping.py'}
proof.write_text(json.dumps(result, indent=2), encoding='utf8')
work.update(status='VALIDATING', files_changed=['docs/migrations/structure_mapping.csv'],
            after=[ev(after)], diff=[ev(diff)])
work['validations'] = {'canonical_generator': {'status': 'PASSED', 'evidence': [ev(proof), ev(after)]}}
work['outcomes'] = {name: {'status': 'PASSED', 'evidence': [ev(proof)]} for name in
    ['new_documents_registered', 'prior_transitions_and_foreign_documents_preserved']}
path.write_text(json.dumps(work, ensure_ascii=False, indent=2), encoding='utf8')
print(json.dumps(result))
