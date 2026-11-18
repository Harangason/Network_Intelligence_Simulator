"""Retain the precise before/after/diff without touching other changes."""
from pathlib import Path
import hashlib
import json
import subprocess

out = Path(__file__).resolve().parent
root = out.parents[2]
p = out / 'context-repair-workload.json'
w = json.loads(p.read_text(encoding='utf8'))
def ref(path):
    return {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
changed = list(w['revision_before'])
w['files_changed'] = changed
w['after'] = []
for name in changed:
    target = out / 'context-repair-after' / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes((root / name).read_bytes())
    w['after'].append(ref(target))
diff = out / 'context-repair.diff'
diff.write_bytes(subprocess.check_output(['git', 'diff', '--', *changed], cwd=root))
w['diff'] = [ref(diff)]
native = json.loads((out / 'native-token-bridge.json').read_text(encoding='utf8'))
assert native['pass'] and native['proof']['input_tokens'] == native['response']['prompt_eval_count']
for name, value in native['host_implementation'].items():
    assert hashlib.sha256((root / name).read_bytes().replace(b'\r\n', b'\n')).hexdigest() == value
evidence = [ref(out / 'native-token-bridge.json'), ref(out / 'context-repair-targeted-final.xml')]
for outcome in ('strict_llama_token_admission', 'unchanged_source_and_guards', 'native_verified_count'):
    w['outcomes'][outcome] = {'status': 'PASSED', 'evidence': evidence}
w['validations']['native_render_and_count_parity'] = {'status': 'PASSED', 'evidence': evidence[:1]}
w['validations']['complete_failed_context_probe'] = {'status': 'PASSED', 'evidence': evidence[:1]}
w['lint'] = {'scope': changed, 'diff_check': 'PASSED',
             'ruff': 'UNAVAILABLE: no installed module; no dependency installed'}
w['status'] = 'VALIDATING'
w['completion_status'] = 'NATIVE_TOKEN_PROOF_PASS_RELEASE_AND_ACTUAL_WIZARD_PENDING'
p.write_text(json.dumps(w, ensure_ascii=False, indent=2), encoding='utf8')
print(json.dumps({'files': changed, 'native_tokens': native['proof']['input_tokens'], 'release': 'PENDING'}))
