"""One explicitly authorized archived PASS image; no other Docker mutation."""
from pathlib import Path
import datetime
import hashlib
import json
import runpy
import subprocess

ROOT = Path(__file__).resolve().parents[4]
OUT = Path(__file__).resolve().parent
TAG = 'networkis:candidate-cd21261e671d'
IMAGE = 'sha256:3c7d7baac3403bdfa63cf02c7c0245551738ee570fb1d59fd2cb27439e36478c'
PRODUCTION = 'sha256:c9a9863c261425e684fee2bd7a811df63dc27473508f818caf3afa562077bd57'
ROLLBACK = 'sha256:ec587fe115fa2b9d683586029c4cd3c9d8b1e575e13c2575c7618d24425e0b70'
ARCHIVE = Path('F:/CodexOrdner/NIS-Archive/historical-candidates/cd21261e671d/image.tar')
ARCHIVE_SHA = '122eabebb40ab658b13b71e5bb6841191d696b4422b7ce039521d3ec078feca6'
PROOF_SHA = '988ec5bc372d10815186ff886bc14e9dc122c4e920d7f4da99e63126d62df84d'
DOCKER = json.loads((ROOT/'config/networkis.resources.json').read_text())['paths']['docker_cli']
delivery = runpy.run_path(str(ROOT/'scripts/release-and-deploy.py'), run_name='nis_cleanup_delivery')

def docker(*args):
    return subprocess.check_output([DOCKER, *args], text=True).strip()

def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def containers():
    ids = docker('container', 'ls', '-aq', '--no-trunc').split()
    return [json.loads(line) for line in docker('inspect', *ids, '--format',
        '{"id":{{json .Id}},"image":{{json .Image}},"name":{{json .Name}},"state":{{json .State.Status}}}').splitlines()] if ids else []

with delivery['gate_lock'](ROOT):
    proof_path = OUT/'historical-cd2126-archive-verification.json'
    assert sha(proof_path) == PROOF_SHA, 'Archive verification evidence changed'
    proof = json.loads(proof_path.read_text())
    assert proof['image_id'] == IMAGE and proof['docker_descriptor']['digest'] == IMAGE
    assert proof['docker_manifest_layers'] == 17 and len(proof['verified_objects']) == 23
    assert ARCHIVE.stat().st_size == proof['archive_bytes'] == 2077338624
    assert sha(ARCHIVE) == ARCHIVE_SHA == proof['archive_sha256']
    receipts = []
    for path in delivery['receipt_paths']():
        receipt = json.loads(path.read_text(encoding='utf-8-sig'))
        if receipt.get('image_id') == IMAGE:
            assert receipt.get('status') == 'PASS' and receipt.get('image_tag') == TAG
            receipts.append({'path': str(path.resolve()), 'status': receipt['status'], 'sha256': sha(path)})
    assert receipts and receipts == proof['original_receipts'], 'Historical receipt binding changed'
    assert sha(ARCHIVE.parent/'receipt.json') == receipts[0]['sha256']
    before = containers()
    assert not any(row['image'] == IMAGE for row in before), 'Image is container-referenced'
    assert docker('inspect', 'NetworkIS', '--format', '{{.Image}}') == PRODUCTION
    assert docker('image', 'inspect', ROLLBACK, '--format', '{{.Id}}') == ROLLBACK
    info = json.loads(docker('image', 'inspect', TAG))[0]
    assert info['Id'] == IMAGE and set(info['RepoTags']) == {TAG}
    assert info['Descriptor'] == proof['docker_descriptor']
    count_before = len(set(docker('image', 'ls', 'networkis', '--no-trunc', '--format', '{{.ID}}').split()))
    audit = {'authorization': 'Explicit user approval: remove only candidate-cd21261e671d, preserve archive.',
        'at': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'tag': TAG, 'image_id': IMAGE,
        'archive': str(ARCHIVE), 'archive_sha256': ARCHIVE_SHA, 'archive_retained': True,
        'complete_archive_verification': {'path': str(proof_path), 'sha256': PROOF_SHA},
        'receipts': receipts, 'containers_before': before, 'protected_images': [PRODUCTION, ROLLBACK],
        'image_count_before': count_before, 'command': [DOCKER, 'image', 'rm', '--no-prune', TAG]}
    (OUT/'authorized-cd2126-removal-before.json').write_text(json.dumps(audit, indent=2)+'\n')
    assert not any(row['image'] == IMAGE for row in containers())
    assert docker('image', 'inspect', TAG, '--format', '{{.Id}}') == IMAGE
    audit['docker_result'] = docker('image', 'rm', '--no-prune', TAG)
    after_images = set(docker('image', 'ls', 'networkis', '--no-trunc', '--format', '{{.ID}}').split())
    assert IMAGE not in after_images and len(after_images) == count_before - 1
    assert docker('inspect', 'NetworkIS', '--format', '{{.Image}}') == PRODUCTION
    assert docker('image', 'inspect', ROLLBACK, '--format', '{{.Id}}') == ROLLBACK
    assert ARCHIVE.is_file() and ARCHIVE.stat().st_size == 2077338624
    audit.update(status='EXACT_AUTHORIZED_PASS_IMAGE_REMOVED_ARCHIVE_RETAINED', image_count_after=len(after_images), containers_after=containers())
    (OUT/'authorized-cd2126-removal-result.json').write_text(json.dumps(audit, indent=2)+'\n')
    print(json.dumps({key:audit[key] for key in ('status','image_id','image_count_before','image_count_after','archive_retained')}), flush=True)
