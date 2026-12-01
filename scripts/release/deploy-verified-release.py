"""Deploy only an immutable candidate with a complete successful gate receipt."""

import sys as _entry_sys
from pathlib import Path as _EntryPath
_entry_sys.path.insert(0, str(_EntryPath(__file__).resolve().parents[2]))
_entry_sys.path.insert(0, str(_EntryPath(__file__).resolve().parents[1]))
import argparse
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import re
import time
from urllib.request import urlopen
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[2]


def snapshot_existing_volume(docker, image, build_id):
    """Read-only backup precedes any production container replacement."""
    exists = subprocess.run([docker, 'volume', 'inspect', 'networkis-runtime-data'], capture_output=True)
    if exists.returncode:
        return
    root = (ROOT / 'artifacts/migrations').resolve()
    destination = root / ('production-' + build_id + '-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    if not destination.resolve().is_relative_to(root):
        raise ValueError('Snapshot destination escapes the migration evidence root')
    destination.mkdir(parents=True, exist_ok=False)
    subprocess.run([docker, 'run', '--rm', '--network', 'none', '--entrypoint', 'python',
                    '--mount', 'type=volume,source=networkis-runtime-data,target=/source,readonly',
                    '--mount', 'type=bind,source=' + str(destination) + ',target=/snapshot',
                    image, '/app/scripts/migrations/snapshot_volume.py', '/source', '/snapshot'], check=True)
    receipt = json.loads((destination / 'snapshot-receipt.json').read_text(encoding='utf-8'))
    if receipt.get('status') != 'SNAPSHOT_VERIFIED':
        raise RuntimeError('Production storage snapshot was not verified')


def verify_local_checkout(receipt, source, commit, verification):
    """Refuse a tested image assembled from a different local source or test set."""
    if source != receipt.get('initial_source_sha256'):
        raise SystemExit('Deployment refused: canonical application source differs from the tested image.')
    if verification != receipt.get('verification_sha256'):
        raise SystemExit('Deployment refused: canonical release tests differ from the PASS receipt.')
    if not commit or commit != receipt.get('initial_commit_id') or commit != receipt.get('release', {}).get('commit_id'):
        raise SystemExit('Deployment refused: canonical Git revision differs from the PASS receipt.')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('receipt', type=Path)
    parser.add_argument('--compose', action='append', default=[])
    args = parser.parse_args()
    receipt = json.loads(args.receipt.read_text(encoding='utf-8'))
    required = {'typecheck','frontend-tests','backend-tests','browser-e2e','small-http','large-http'}
    checks = {item['name'] for item in receipt.get('checks',[]) if item['exit_code']==0}
    if receipt.get('status')!='PASS' or receipt.get('development_only') or not required <= checks:
        raise SystemExit('Deployment refused: a complete production release gate PASS is required.')
    database_image = receipt.get('database_image_id', '')
    if (not receipt.get('database_release_required')
            or not re.fullmatch(r'sha256:[0-9a-f]{64}', database_image)
            or receipt.get('database_extensions') != {'vector': '0.8.7'}):
        raise SystemExit('Deployment refused: the tested PostgreSQL/pgvector identity is missing.')
    if not receipt.get('verification_sha256') or not receipt.get('initial_source_sha256') or (
            receipt['initial_source_sha256'] != receipt.get('release', {}).get('source_sha256')):
        raise SystemExit('Deployment refused: tests and candidate must be bound to the initial source identity.')
    identity_spec = importlib.util.spec_from_file_location('delivery', ROOT / 'scripts/release-and-deploy.py')
    delivery = importlib.util.module_from_spec(identity_spec)
    identity_spec.loader.exec_module(delivery)
    verify_local_checkout(receipt, *delivery.current_identity())
    spec=importlib.util.spec_from_file_location('isolation',ROOT/'scripts/run-isolated-tests.py')
    isolation=importlib.util.module_from_spec(spec); spec.loader.exec_module(isolation)
    docker=isolation.docker_executable(); image=receipt['image_id']
    actual=subprocess.check_output([docker,'image','inspect',image,'--format','{{.Id}}'],text=True).strip()
    if image!=actual: raise SystemExit('Deployment refused: candidate image identity changed.')
    manifest=json.loads(subprocess.check_output([docker,'run','--rm','--entrypoint','cat',image,'/app/backend/nis/app/build-info.json'],text=True))
    if manifest['source_sha256']!=receipt['release']['source_sha256']:
        raise SystemExit('Deployment refused: source identity differs from tested receipt.')
    actual_db = subprocess.check_output([docker, 'image', 'inspect', database_image, '--format', '{{.Id}}'], text=True).strip()
    if actual_db != database_image:
        raise SystemExit('Deployment refused: tested PostgreSQL image identity changed.')
    from release.postgres_backup import backup_and_verify, quiescent_product_database
    backup_path = ROOT/'artifacts/migrations'/('postgres-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    env={**os.environ,'NETWORKIS_RELEASE_IMAGE':image,'NETWORKIS_DB_RELEASE_IMAGE':database_image}
    files=args.compose or [str(ROOT/'docker-compose.networkis.yml')]
    command=[docker,'compose']
    for path in files: command+=['-f',path]
    with quiescent_product_database(docker, tested_image=database_image,
                                   evidence=backup_path.with_suffix('.cutover.json')) as cutover:
        snapshot_existing_volume(docker, image, manifest['build_id'])
        database_backup = backup_and_verify(docker, 'NetworkIS-db', database_image, backup_path, migrate=True)
        if database_backup['status'] != 'RESTORE_VERIFIED':
            raise RuntimeError('PostgreSQL recovery has not been verified.')
        cutover.assert_backup_current(database_backup)
        # Keep the app stopped until the exact tested DB is ready and write
        # admission is restored. No build or source substitution is possible.
        subprocess.run([*command,'up','-d','--no-build','networkis-db'],cwd=ROOT,env=env,check=True)
        for _ in range(120):
            if subprocess.run([docker,'exec','NetworkIS-db','sh','-c',
                'exec pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"'], capture_output=True).returncode == 0:
                break
            time.sleep(.5)
        else:
            raise RuntimeError('Replacement PostgreSQL did not become ready.')
        cutover.admit_replacement_database()
        cutover.resume_database_writes(commit_cutover=True)
        subprocess.run([*command,'up','-d','--no-build'],cwd=ROOT,env=env,check=True)
        for _ in range(180):
            try:
                with urlopen('http://127.0.0.1:13500/api/ready', timeout=2) as response:
                    if response.status == 200:
                        break
            except Exception:
                pass
            time.sleep(1)
        else:
            raise RuntimeError('Production readiness failed after the database migration.')
    approved=ROOT/'var/data/verified-release.json'
    approved.parent.mkdir(parents=True,exist_ok=True)
    approved.write_text(json.dumps({'image_id':image,'database_image_id':database_image,
        'database_restore_receipt':str(backup_path/'restore-receipt.json'),
        'receipt':str(args.receipt.resolve()),'release':manifest},indent=2)+'\n',encoding='utf-8')


if __name__=='__main__': main()
