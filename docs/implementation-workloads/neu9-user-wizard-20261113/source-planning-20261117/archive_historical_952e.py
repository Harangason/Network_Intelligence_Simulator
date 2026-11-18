"""Archive/verify one historical PASS candidate; no deletion is authorized or performed."""
from pathlib import Path
import datetime
import gzip
import hashlib
import json
import subprocess
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[4]
OUT = Path(__file__).resolve().parent
IMAGE = 'sha256:3792d2e086e43af616d9fb63fd371c352fe101db5136b84f381cd9999363785b'
TAG = 'networkis:candidate-952edd277e95'
RECEIPT = ROOT / 'backend/test-output/release-gates/delivery-996d5008074f/952edd277e95/receipt.json'
ARCHIVE = Path('F:/CodexOrdner/NIS-Archive/historical-candidates/952edd277e95')

DOCKER = json.loads((ROOT / 'config/networkis.resources.json').read_text(encoding='utf-8'))['paths']['docker_cli']

def docker(*args):
    return subprocess.check_output([DOCKER, *args], text=True).strip()

def digest(stream):
    h = hashlib.sha256()
    while chunk := stream.read(1024 * 1024): h.update(chunk)
    return h.hexdigest()

def receipt_matches():
    rows = []
    for p in (ROOT / 'backend/test-output/release-gates').rglob('receipt.json'):
        r = json.loads(p.read_text(encoding='utf-8-sig'))
        if r.get('image_id') == IMAGE:
            rows.append({'path': str(p.resolve()), 'status': r.get('status'),
                         'sha256': hashlib.sha256(p.read_bytes()).hexdigest()})
    assert rows and all(row['status'] == 'PASS' for row in rows), rows
    return rows

receipt = json.loads(RECEIPT.read_text(encoding='utf-8-sig'))
assert receipt['status'] == 'PASS' and receipt['image_id'] == IMAGE and receipt['image_tag'] == TAG
matches = receipt_matches()
info = json.loads(docker('image', 'inspect', TAG))[0]
assert info['Id'] == IMAGE and set(info['RepoTags']) == {TAG}
ids = docker('container', 'ls', '-aq', '--no-trunc').split()
containers = [json.loads(line) for line in docker('inspect', *ids, '--format',
    '{"id":{{json .Id}},"image":{{json .Image}},"state":{{json .State.Status}}}').splitlines()] if ids else []
assert not any(row['image'] == IMAGE for row in containers)
production = docker('inspect', 'NetworkIS', '--format', '{{.Image}}')
assert production != IMAGE
archive = ARCHIVE / 'image.tar'
assert sys.argv[1:] in ([], ['--verify-existing'])
if sys.argv[1:] == ['--verify-existing']:
    assert archive.is_file() and (ARCHIVE / 'receipt.json').read_bytes() == RECEIPT.read_bytes()
else:
    ARCHIVE.mkdir(parents=True, exist_ok=False)
    (ARCHIVE / 'receipt.json').write_bytes(RECEIPT.read_bytes())
    subprocess.run([DOCKER, 'image', 'save', '--output', str(archive), TAG], check=True)
assert json.loads(docker('image', 'inspect', TAG))[0]['Id'] == IMAGE
verified = {}
with tarfile.open(archive, 'r:') as tar:
    names = set(tar.getnames())
    def read(name):
        assert name in names and not Path(name).is_absolute() and '..' not in Path(name).parts
        return tar.extractfile(name).read()
    def verify_descriptor(d):
        algorithm, value = d['digest'].split(':', 1)
        assert algorithm == 'sha256'
        name = 'blobs/sha256/' + value
        member = tar.getmember(name)
        assert member.size == d['size']
        if name in verified: return
        with tar.extractfile(member) as f: assert digest(f) == value
        verified[name] = {'sha256': value, 'bytes': member.size, 'media_type': d.get('mediaType')}
        kind = d.get('mediaType', '')
        if 'manifest' in kind or 'index' in kind:
            body = json.loads(read(name))
            for item in body.get('manifests', []): verify_descriptor(item)
            if body.get('config'): verify_descriptor(body['config'])
            for item in body.get('layers', []): verify_descriptor(item)
            if body.get('subject'): verify_descriptor(body['subject'])
    index_bytes = read('index.json')
    index_sha = hashlib.sha256(index_bytes).hexdigest()
    index = json.loads(index_bytes)
    assert index['schemaVersion'] == 2 and index['manifests']
    descriptor = info['Descriptor']
    assert descriptor['digest'] == IMAGE and any(
        all(d.get(key) == descriptor[key] for key in ('digest', 'size', 'mediaType'))
        for d in index['manifests'])
    for d in index['manifests']: verify_descriptor(d)
    manifests = json.loads(read('manifest.json'))
    assert len(manifests) == 1 and TAG in manifests[0]['RepoTags']
    m = manifests[0]
    config_bytes = read(m['Config'])
    config_sha = hashlib.sha256(config_bytes).hexdigest()
    assert m['Config'] == 'blobs/sha256/' + config_sha
    assert m['Config'] in verified and 'config' in verified[m['Config']]['media_type']
    config = json.loads(config_bytes)
    diff_ids = config['rootfs']['diff_ids']
    assert diff_ids == info['RootFS']['Layers']
    assert len(diff_ids) == len(m['Layers'])
    for name, expected in zip(m['Layers'], diff_ids):
        with tar.extractfile(name) as f: raw_hash = digest(f)
        if 'sha256:' + raw_hash != expected:
            with tar.extractfile(name) as f:
                with gzip.GzipFile(fileobj=f) as uncompressed:
                    assert 'sha256:' + digest(uncompressed) == expected
        verified.setdefault(name, {'sha256': raw_hash, 'bytes': tar.getmember(name).size})
with archive.open('rb') as f: archive_sha = digest(f)
audit = {'status': 'COMPLETE_RECOVERABLE_HISTORICAL_PASS_ARCHIVE_VERIFIED_NO_DELETION',
    'captured_at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
    'image_id': IMAGE, 'tag': TAG, 'archive_path': str(archive), 'archive_sha256': archive_sha,
    'archive_bytes': archive.stat().st_size, 'original_receipts': matches,
    'docker_descriptor': descriptor, 'docker_config_sha256': config_sha, 'verified_objects': verified,
    'docker_manifest_layers': len(diff_ids), 'index_sha256': index_sha,
    'container_inventory': containers, 'production_image': production,
    'authorization': 'Read-only image export for review; user authorized deleting only cd21261e671d, not this historical PASS candidate. No feature-delivery equivalence asserted.',
    'next_action': 'Fresh all-container/tag/receipt checks required before exact no-prune removal; no deletion performed here.'}
for path in (ARCHIVE/'archive-verification.json', OUT/'historical-952e-archive-verification.json'):
    path.write_text(json.dumps(audit, indent=2)+'\n', encoding='utf-8')
print(json.dumps({'status': audit['status'], 'archive_sha256': archive_sha,
    'layers': len(diff_ids), 'verified_objects': len(verified), 'image_id': IMAGE}), flush=True)
