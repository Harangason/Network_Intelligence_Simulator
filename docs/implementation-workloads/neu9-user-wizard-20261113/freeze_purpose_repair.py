"""Freeze before/after/diff evidence without modifying application inputs."""
from pathlib import Path
import difflib
import hashlib
import json

out = Path(__file__).resolve().parent
root = out.parents[2]
path = out / 'purpose-repair-workload.json'
work = json.loads(path.read_text(encoding='utf8'))
def evidence(path):
    return {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
changes, after = [], []
for name in work['revision_before']:
    current, before = root / name, out / 'purpose-repair-before' / name
    assert evidence(before)['sha256'] == work['revision_before'][name]
    target = out / 'purpose-repair-after' / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(current.read_bytes())
    after.append(evidence(target))
    changes.extend(difflib.unified_diff(before.read_text().splitlines(keepends=True),
        current.read_text().splitlines(keepends=True), fromfile='before/' + name, tofile='after/' + name))
diff = out / 'purpose-repair.diff'
diff.write_text(''.join(changes), encoding='utf8')
proof = out / 'native-purpose-bound-20261116' / 'verification.json'
assert json.loads(proof.read_text(encoding='utf8'))['pass'] is True
work.update(status='VALIDATING', files_changed=list(work['revision_before']),
            after=after, diff=[evidence(diff)])
work['validations'] = {'native_original_context': {'status': 'PASSED', 'evidence': [evidence(proof)]}}
work['outcomes'] = {'native_inventory_finishes_without_prose_loop': {
    'status': 'PASSED', 'evidence': [evidence(proof)]}}
path.write_text(json.dumps(work, ensure_ascii=False, indent=2), encoding='utf8')
print(json.dumps({'files': len(after), 'native_pass': True, 'actual_wizard_complete': False}))
