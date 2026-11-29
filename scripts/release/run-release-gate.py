"""Build once, test that immutable image in a disposable stack, emit a receipt.

This command never restarts or modifies NetworkIS/NetworkIS-db. A failed gate
retains reports but cannot issue a PASS receipt for deployment.
"""
from __future__ import annotations

import sys as _entry_sys
from pathlib import Path as _EntryPath
_entry_sys.path.insert(0, str(_EntryPath(__file__).resolve().parents[1]))

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import time
from urllib.request import urlopen
from release_storage import CACHE_POLICY, default_storage_paths, disk_readiness, image_budget

ROOT = Path(__file__).resolve().parents[2]
from postgres_image import ensure_image as ensure_postgres_image


def frontend_test_files(frontend_root: Path) -> list[str]:
    """Discover actual tests across feature/shared owners; an empty run is invalid."""
    paths = sorted(path.relative_to(frontend_root).as_posix()
                   for path in (frontend_root / 'src').rglob('*.test.mjs') if path.is_file())
    if not paths:
        raise RuntimeError('No frontend tests discovered; refusing an empty release test run.')
    return paths


def verification_manifest():
    paths = set((ROOT/'backend/tests').rglob('*')) | set((ROOT/'frontend/e2e').rglob('*')) | set((ROOT/'tests/fixtures').rglob('*'))
    paths.update((ROOT/'scripts/tests').rglob('*.py'))
    paths.update((ROOT/'frontend/src').rglob('*.test.*'))
    paths.update((ROOT/'scripts/release').glob('*.py'))
    paths.update((ROOT/'scripts/verification').glob('*.py'))
    paths.update(ROOT/name for name in ('start-networkis.ps1', 'scripts/dev/start-networkis.ps1', 'host_metrics_bridge.py'))
    paths.add(ROOT/'docker-compose.networkis.yml')
    paths.update(ROOT/name for name in ('frontend/playwright.config.ts',
        'scripts/run-release-gate.py', 'scripts/run-isolated-tests.py',
        'scripts/verify-live-wizard.py', 'scripts/deploy-verified-release.py',
        'scripts/release-and-deploy.py',
        'scripts/release_storage.py',
        '.github/workflows/wizard-release-gate.yml'))
    hashes = {path.relative_to(ROOT).as_posix(): hashlib.sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest()
              for path in sorted(paths) if path.is_file() and '__pycache__' not in path.parts}
    return hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()


def local_ai_model_environment():
    """Forward explicit existing configuration without inventing model defaults."""
    names = ('LOCAL_AI_MODEL', 'LOCAL_AI_FAST_MODEL', 'NIS_LOCAL_TOKENIZER_URL',
            'NIS_EMBEDDING_PROVIDER', 'NIS_EMBEDDING_BASE_URL', 'NIS_EMBEDDING_MODEL',
            'NIS_EMBEDDING_REVISION', 'NIS_EMBEDDING_DIMENSIONS', 'NIS_EMBEDDING_CONTEXT_TOKENS',
            'NIS_EMBEDDING_NUM_GPU', 'NIS_EMBEDDING_DOCUMENT_PREFIX', 'NIS_EMBEDDING_QUERY_PREFIX',
            'NIS_EMBEDDING_MIN_SIMILARITY')
    result = {}
    for name in names:
        raw = os.environ.get(name, '')
        value = raw if name.endswith('_PREFIX') else raw.strip()
        if value.strip():
            result[name] = value
    return result


def local_ai_model_arguments(environment):
    return [argument for name, value in environment.items() for argument in ('-e', f'{name}={value}')]


def main():
    spec = importlib.util.spec_from_file_location('gate_delivery', ROOT / 'scripts/release-and-deploy.py')
    delivery = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(delivery)
    with delivery.gate_lock(ROOT):
        return run_gate(delivery)


def run_gate(delivery):
    parser = argparse.ArgumentParser()
    parser.add_argument('--image', help='Already built candidate image; must contain the current source manifest.')
    parser.add_argument('--output', type=Path, default=ROOT / 'backend/test-output/release-gates')
    parser.add_argument('--keep', action='store_true', help='Keep only this isolated stack on failure for diagnosis.')
    parser.add_argument('--prepare', action='store_true', help='Build/start an isolated development stack; never issues a release PASS.')
    parser.add_argument('--development-base', help='Only with --prepare: reuse installed runtime dependencies while iterating.')
    parser.add_argument('--builder', help='Existing dedicated nis-* buildx builder; never creates or prunes a builder.')
    parser.add_argument('--docker-storage-path', type=Path, help='Also check a custom Docker data volume before build.')
    args = parser.parse_args()
    if args.development_base and not args.prepare:
        parser.error('--development-base cannot produce a release PASS; use a clean Dockerfile build for the gate.')
    if args.builder:
        from release_storage import cache_cleanup_proposal
        try:
            cache_cleanup_proposal(args.builder)
        except ValueError as error:
            parser.error(str(error))
    module = importlib.util.spec_from_file_location('nis_isolation', ROOT / 'scripts/run-isolated-tests.py')
    isolation = importlib.util.module_from_spec(module); module.loader.exec_module(isolation)
    info_spec = importlib.util.spec_from_file_location('nis_build_info', ROOT/'scripts/write-build-info.py')
    info = importlib.util.module_from_spec(info_spec); info_spec.loader.exec_module(info)
    initial_manifest = info.build_manifest()
    initial_source_sha256 = initial_manifest['source_sha256']
    initial_commit_id = initial_manifest['commit_id']
    docker = isolation.docker_executable()
    paths = list(delivery.receipt_paths())
    if args.output.resolve() != (ROOT / 'backend/test-output/release-gates').resolve() and args.output.exists():
        paths.extend(args.output.rglob('receipt.json'))
    ai_url = os.environ.get('NIS_E2E_LOCAL_AI_BASE_URL', 'http://127.0.0.1:1/v1').strip()
    model_environment = local_ai_model_environment()
    existing = delivery.prepared_stack(docker, paths, initial_source_sha256, initial_commit_id,
                                      prepare=args.prepare, keep=args.keep, ai_url=ai_url,
                                      image=args.image, development_base=args.development_base,
                                      model_environment=model_environment)
    if existing:
        current = info.build_manifest()
        if (current['source_sha256'], current['commit_id']) != (initial_source_sha256, initial_commit_id):
            raise RuntimeError('Sources changed while checking the prepared stack; no build was started.')
        path, previous = existing
        print(json.dumps({'status': 'PREPARED', 'reused_stack': True,
                          'receipt': str(path), 'base_url': previous['base_url']}), flush=True)
        return 0
    if not args.image and not args.development_base:
        args.image = delivery.reusable_image(paths, initial_source_sha256, initial_commit_id)
    token = secrets.token_hex(6)
    output = args.output.resolve() / token; output.mkdir(parents=True, exist_ok=True)
    names = {key: 'nis-e2e-' + key + '-' + token for key in ('db', 'app', 'network', 'runtime')}
    password = secrets.token_hex(24)
    env = {**os.environ, 'POSTGRES_PASSWORD': password}
    receipt = {'schema_version': 1, 'status': 'RUNNING', 'gate_pid': os.getpid(), 'checks': [], 'containers': names,
               'initial_source_sha256': initial_source_sha256, 'initial_commit_id': initial_commit_id,
               'verification_sha256': verification_manifest()}
    receipt['local_ai_model_environment'] = model_environment
    receipt['database_release_required'] = True
    receipt['storage'] = {'retention': 'PROTECTED_PENDING_FEATURE_AUDIT',
                          'cache_policy': CACHE_POLICY, 'builder': args.builder,
                          'automatic_image_cleanup': False}
    created = []
    def save_receipt():
        (output/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
    save_receipt()
    def run(command, *, environment=env, cwd=ROOT, name=None):
        with (output / ((name or 'command-' + str(len(receipt['checks']))) + '.log')).open('w', encoding='utf-8') as log:
            result = subprocess.run(command, cwd=cwd, env=environment, stdout=log, stderr=subprocess.STDOUT)
        receipt['checks'].append({'name': name, 'exit_code': result.returncode})
        save_receipt()
        if result.returncode:
            raise RuntimeError(f'{name or "Command"} failed; see {output}')
    def control(*command):
        return subprocess.check_output([docker, *command], env=env, text=True).strip()
    try:
        database_image = ensure_postgres_image(docker)
        receipt['database_image_id'] = database_image
        if not args.image:
            paths = default_storage_paths(ROOT)
            if args.docker_storage_path:
                paths.append(args.docker_storage_path)
            receipt['storage']['disk_readiness'] = disk_readiness(paths)
            save_receipt()
            if not receipt['storage']['disk_readiness']['ready']:
                raise RuntimeError('Insufficient disk budget: 20 GiB free is required on source/system/Docker storage volumes before a candidate build. Review the storage audit; no automatic prune is performed.')
            receipt['storage']['image_budget'] = image_budget(
                control('image', 'ls', 'networkis', '--no-trunc', '--format', '{{.ID}}').splitlines())
            save_receipt()
            if not receipt['storage']['image_budget']['ready']:
                raise RuntimeError('NetworkIS image retention budget reached (100 immutable images). Review and accept a feature audit before exact scoped cleanup; no automatic image prune is performed.')
        node = shutil.which('node') or r'C:\Program Files\nodejs\node.exe'
        if not args.prepare:
            release_tests = sorted(str(path.relative_to(ROOT)) for path in (ROOT/'scripts/tests').glob('test_release*.py'))
            run([sys.executable, '-m', 'pytest', *release_tests, '-q', '-p', 'no:cacheprovider'], name='storage-tests')
            run([node, 'node_modules/typescript/bin/tsc', '--noEmit', '--incremental', 'false'], cwd=ROOT/'frontend', name='typecheck')
            run([node, '--experimental-strip-types', '--test', *frontend_test_files(ROOT/'frontend')], cwd=ROOT/'frontend', name='frontend-tests')
            run([sys.executable, str(ROOT/'scripts/run-isolated-tests.py'), '--image', database_image,
                 '--', 'backend/tests', '-q'], name='backend-tests')
        if initial_source_sha256 != info.build_manifest()['source_sha256']:
            raise RuntimeError('Sources changed during unit verification. Repeat the gate from the initial source.')
        if receipt['verification_sha256'] != verification_manifest():
            raise RuntimeError('Tests changed during unit verification. Repeat the gate before building a candidate.')
        if not initial_commit_id:
            raise RuntimeError('Git revision is unavailable. A candidate needs a real base commit identity.')
        image = args.image or 'networkis:candidate-' + token
        receipt['image_tag'] = image
        save_receipt()  # Record provenance even when a build or later inspection fails.
        if not args.image:
            command = [docker, 'build', '-t', image, '--build-arg', 'NIS_BUILD_COMMIT_ID=' + initial_commit_id]
            if args.builder:
                command = [docker, 'buildx', 'build', '--builder', args.builder, '--load',
                           '-t', image, '--build-arg', 'NIS_BUILD_COMMIT_ID=' + initial_commit_id]
            command += ['--label', 'networkis.release.gate=' + token,
                        '--label', 'networkis.release.source=' + initial_source_sha256]
            if args.development_base:
                base_id = control('image','inspect',args.development_base,'--format','{{.Id}}')
                development_file = output/'Dockerfile.development'
                development_file.write_text(f'FROM {args.development_base}\nLABEL networkis.development=true\nCOPY . /app\nARG NIS_BUILD_COMMIT_ID\nRUN NIS_BUILD_COMMIT_ID="$NIS_BUILD_COMMIT_ID" python /app/scripts/write-build-info.py\nRUN cd /app/frontend && node /usr/local/lib/node_modules/npm/bin/npm-cli.js run build\n',encoding='utf-8')
                receipt['development_base_id'] = base_id
                command += ['-f', str(development_file)]
                receipt['development_only'] = True
            run([*command, '.'], name='production-build')
        image_id = control('image', 'inspect', image, '--format', '{{.Id}}')
        receipt['image_id'] = image_id
        image_config = json.loads(control('image', 'inspect', image_id))[0]['Config']
        if image_config.get('Labels', {}).get('networkis.development') == 'true':
            receipt['development_only'] = True
            if not args.prepare:
                raise RuntimeError('Development images cannot be release candidates. Build using the production Dockerfile.')
        manifest = json.loads(control('run', '--rm', '--entrypoint', 'cat', image_id, '/app/backend/nis/app/build-info.json'))
        if manifest['source_sha256'] != initial_source_sha256 or initial_source_sha256 != info.build_manifest()['source_sha256']:
            raise RuntimeError('Candidate source differs from the working tree. Build a new candidate.')
        if manifest.get('commit_id') != initial_commit_id or info.build_manifest()['commit_id'] != initial_commit_id:
            raise RuntimeError('Candidate Git revision differs from the verified base commit.')
        receipt['release'] = manifest
        control('volume', 'create', '--label', 'networkis.test=disposable', names['runtime']); created.append(('volume', names['runtime']))
        control('network', 'create', '--label', 'networkis.test=disposable', names['network']); created.append(('network', names['network']))
        control('run', '-d', '--name', names['db'], '--network', names['network'], '--network-alias', 'test-db',
                '--label', 'networkis.test=disposable', '-e', 'POSTGRES_USER=nis_test', '-e', 'POSTGRES_DB=nis_test_e2e',
                '-e', 'POSTGRES_PASSWORD', '--tmpfs', '/var/lib/postgresql/data', database_image)
        created.append(('container', names['db']))
        for _ in range(120):
            if subprocess.run([docker,'exec',names['db'],'pg_isready','-U','nis_test','-d','nis_test_e2e'], capture_output=True).returncode == 0: break
            time.sleep(.5)
        else: raise RuntimeError('Test database failed readiness.')
        env['DATABASE_URL'] = f'postgresql://nis_test:{password}@test-db:5432/nis_test_e2e'
        with socket.socket() as reservation:
            reservation.bind(('127.0.0.1', 0))
            app_port = reservation.getsockname()[1]
        # Record an explicit host port. Docker's "::13500" dynamic publication
        # selects a different port after restart, invalidating browser recovery.
        local_ai_base_url = ai_url
        control('run', '-d', '--name', names['app'], '--network', names['network'], '--label', 'networkis.test=disposable',
                '-e', 'DATABASE_URL', '-e', 'NETWORKIS_ALLOW_NON_CANONICAL_ROOT=1', '-e', 'NUMERIC_ACCELERATOR=cpu',
                '-e', 'NIS_DATA_DIR=/app/var/data', '-e', 'NIS_RUNTIME_DIR=/app/var/runtime', '-e', 'SIMULATION_EXECUTOR=thread',
                '-e', 'AI_PROVIDER=hybrid-demand', '-e', 'CLOUD_ESCALATION=never', '-e', f'LOCAL_AI_BASE_URL={local_ai_base_url}',
                *local_ai_model_arguments(model_environment),
                '-p', f'127.0.0.1:{app_port}:13500', '--mount', 'type=volume,source='+names['runtime']+',target=/app/var/data', image_id)
        created.append(('container', names['app']))
        port = json.loads(control('inspect', names['app']))[0]['NetworkSettings']['Ports']['13500/tcp'][0]['HostPort']
        base = 'http://127.0.0.1:' + port
        receipt['base_url'] = base
        for _ in range(180):
            try:
                with urlopen(base + '/api/ready', timeout=2) as response:
                    if response.status == 200: break
            except Exception: pass
            time.sleep(1)
        else: raise RuntimeError('Test application failed readiness.')
        vector_version = control('exec', names['db'], 'psql', '-U', 'nis_test', '-d', 'nis_test_e2e',
                                 '-Atc', "SELECT extversion FROM pg_extension WHERE extname='vector'").strip()
        if vector_version != '0.8.7':
            raise RuntimeError('Test database does not have the required pgvector 0.8.7 extension.')
        receipt['database_extensions'] = {'vector': vector_version}
        browser_temp = output / 'browser-temp'
        browser_temp.mkdir()
        test_env = {**os.environ, 'TEMP': str(browser_temp), 'TMP': str(browser_temp), 'TMPDIR': str(browser_temp),
                    'NIS_E2E_ISOLATED':'1', 'NIS_E2E_URL':base,
                    'NIS_E2E_APP_CONTAINER':names['app'], 'NIS_TEST_DOCKER':docker,
                    'NIS_E2E_OUTPUT':str(output/'browser'), 'NIS_E2E_REPORT':str(output/'browser.json')}
        # CI and local acceptance use the browser revision pinned by Playwright.
        # A system Chrome override is permitted only for manual diagnostic runs.
        test_env.pop('NIS_E2E_BROWSER_CHANNEL', None)
        if args.prepare:
            receipt['status'] = 'PREPARED'
            return 0
        run([node, 'node_modules/playwright/cli.js', 'test'], environment=test_env, cwd=ROOT/'frontend', name='browser-e2e')
        for name, options in [('small',['--complete-scope']), ('large',['--prompt-file',str(ROOT/'frontend/e2e/fixtures/wizard-large-50-250-250.txt')])]:
            run([sys.executable,str(ROOT/'scripts/verify-live-wizard.py'),'--base-url',base,'--report',str(output/(name+'-http.json')),*options],environment=test_env,name=name+'-http')
        if manifest['source_sha256'] != info.build_manifest()['source_sha256']:
            raise RuntimeError('Sources changed during verification. Candidate cannot be released.')
        if manifest['commit_id'] != info.build_manifest()['commit_id']:
            raise RuntimeError('Git revision changed during verification. Candidate cannot be released.')
        if receipt['verification_sha256'] != verification_manifest():
            raise RuntimeError('Tests changed during verification. Repeat the gate before release.')
        receipt['status'] = 'PASS'
    except (Exception, KeyboardInterrupt) as error:
        receipt.update(status='FAIL',error=str(error))
    finally:
        for kind, name in reversed(created):
            if kind == 'container':
                with (output/(name+'.log')).open('w',encoding='utf-8') as log:
                    subprocess.run([docker,'logs',name],stdout=log,stderr=subprocess.STDOUT)
            if not (receipt['status'] == 'PREPARED' or (args.keep and receipt['status'] != 'PASS')):
                cleanup = [docker, 'rm', '-f', name] if kind=='container' else [docker, kind, 'rm', name]
                result = subprocess.run(cleanup, capture_output=True)
                receipt.setdefault('cleanup', []).append({'kind': kind, 'name': name, 'exit_code': result.returncode})
                if result.returncode:
                    receipt['cleanup_incomplete'] = True
        if receipt.get('cleanup_incomplete'):
            receipt.update(status='FAIL', error='Test stack cleanup failed; reconcile the exact retained resources before another gate.')
        save_receipt()
        print(json.dumps({'status':receipt['status'],'receipt':str(output/'receipt.json')}),flush=True)
    return 0 if receipt['status']=='PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
