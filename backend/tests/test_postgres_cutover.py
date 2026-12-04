"""Own-container cutover fixtures, never canonical product container names."""
import os
import json
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest

from backend.nis.infrastructure.persistence.db import get_connection, close_pool
from backend.nis.engineering.projects.project_context import current_project_id
from scripts.release.postgres_backup import (
    quiescent_product_database, backup_and_verify, _psql, _query, _container_identity)


def _run_in_exclusive_database(request):
    """The rest of the suite may own live pools and background DB readers.

    Reuse the canonical launcher rather than stopping those clients or weakening
    the production quiescence check. The child cannot inherit the suite DSN:
    the launcher replaces it with a new container, database and loopback port.
    """
    source = os.environ['NIS_TEST_DB_CONTAINER']
    parent = os.environ.get('NIS_CUTOVER_PARENT_DATABASE')
    if parent:
        assert source.startswith('nis-test-db-') and source != parent
        return False
    root = Path(__file__).resolve().parents[2]
    environment = {**os.environ, 'NIS_CUTOVER_PARENT_DATABASE': source}
    # pytest's rootdir may be backend/ in a focused invocation and the checkout
    # root in the full gate. Resolve the file independently of that rootdir.
    node_id = str(Path(__file__).resolve()) + '::' + request.node.name
    result = subprocess.run([sys.executable, '-B', str(root/'scripts/run-isolated-tests.py'),
        '--image', os.environ['NIS_TEST_DB_IMAGE'], '--', node_id, '-q'],
        cwd=root, env=environment, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + '\n' + result.stderr
    return True


@pytest.mark.parametrize('failure_phase', ['none', 'before_cutover', 'after_cutover'])
def test_cutover_preserves_sources_and_post_commit_data_on_activation_failure(tmp_path, failure_phase, request):
    if _run_in_exclusive_database(request):
        return
    docker = os.environ['NIS_TEST_DOCKER']
    source, image = os.environ['NIS_TEST_DB_CONTAINER'], os.environ['NIS_TEST_DB_IMAGE']
    assert source.startswith('nis-test-db-')
    app = 'nis-cutover-fixture-' + uuid4().hex[:12]
    with get_connection() as connection:
        connection.execute("INSERT INTO engineering_hardware_nodes(project_id,name) VALUES(%s,'original source')",
                           (current_project_id(),))
    close_pool()  # Product-like app pools must be gone before DB cutover.
    subprocess.run([docker,'run','-d','--name',app,'--network','none','--label','networkis.test=disposable',
                    '--entrypoint','sh',image,'-c','trap "exit 0" INT TERM; touch /tmp/ready; sleep 300 & wait'], check=True, stdout=subprocess.DEVNULL)
    original = _container_identity(docker, app)
    try:
        for _ in range(100):
            if subprocess.run([docker,'exec',app,'test','-e','/tmp/ready'], capture_output=True).returncode == 0:
                break
            time.sleep(.05)
        else:
            pytest.fail('Own cutover fixture did not install its signal handlers.')
        try:
            with quiescent_product_database(docker, tested_image=image,
                    evidence=tmp_path/'cutover.json', app=app, database=source) as cutover:
                assert _container_identity(docker,app)['state'] == 'exited'
                proof = backup_and_verify(docker, source, image, tmp_path/'backup', migrate=True)
                attempted = subprocess.run(_psql(docker,source), input=
                    b"SET lock_timeout='500ms'; INSERT INTO engineering_hardware_nodes(name) VALUES('not admitted');",
                    capture_output=True, timeout=10)
                assert attempted.returncode != 0
                assert b'read-only' in attempted.stderr or b'lock timeout' in attempted.stderr
                cutover.assert_backup_current(proof)
                if failure_phase == 'before_cutover':
                    # Even a privileged writer overriding session defaults must
                    # not commit AFTER the final backup/cutover fingerprint.
                    attempted = subprocess.run(_psql(docker,source), input=
                        b"SET default_transaction_read_only=off; SET lock_timeout='500ms'; "
                        b"INSERT INTO engineering_hardware_nodes(name) VALUES('late external commit');",
                        capture_output=True, timeout=10)
                    assert attempted.returncode != 0 and b'lock timeout' in attempted.stderr
                    cutover.assert_backup_current(proof)
                    raise RuntimeError('simulated pre-cutover failure')
                cutover.admit_replacement_database()  # Same immutable image in this fixture.
                cutover.resume_database_writes(commit_cutover=True)
                if failure_phase == 'after_cutover':
                    _query(docker,source,"INSERT INTO engineering_hardware_nodes(name) "
                           "VALUES('acknowledged after cutover');")
                    raise RuntimeError('simulated activation failure')
        except RuntimeError as error:
            assert failure_phase != 'none' and 'simulated' in str(error)
        else:
            assert failure_phase == 'none'
        assert _query(docker,source,'SHOW default_transaction_read_only;') == ['off']
        if failure_phase != 'none':
            resumed = _container_identity(docker,app)
            assert resumed['id'] == original['id'] and resumed['state'] == 'running'
        if failure_phase == 'after_cutover':
            assert _query(docker,source,"SELECT count(*) FROM engineering_hardware_nodes "
                          "WHERE name='acknowledged after cutover';") == ['1']
            receipt = json.loads((tmp_path/'cutover.json').read_text())
            assert receipt['status'] == 'ACTIVATION_FAILED_KEEP_LIVE_DATABASE'
            assert receipt['data_cutover_committed']
    finally:
        current = _container_identity(docker,app)
        if current['state'] == 'running':
            subprocess.run([docker,'stop','--time','10',original['id']], check=True, stdout=subprocess.DEVNULL)
        subprocess.run([docker,'rm',original['id']], check=True, stdout=subprocess.DEVNULL)


def test_cutover_refuses_external_client_without_terminating_it(tmp_path, request):
    if _run_in_exclusive_database(request):
        return
    docker = os.environ['NIS_TEST_DOCKER']
    source, image = os.environ['NIS_TEST_DB_CONTAINER'], os.environ['NIS_TEST_DB_IMAGE']
    app = 'nis-cutover-fixture-' + uuid4().hex[:12]
    subprocess.run([docker, 'run', '-d', '--name', app, '--network', 'none',
        '--label', 'networkis.test=disposable', '--entrypoint', 'sh', image,
        '-c', 'trap "exit 0" INT TERM; touch /tmp/ready; sleep 300 & wait'],
        check=True, stdout=subprocess.DEVNULL)
    original = _container_identity(docker, app)
    try:
        for _ in range(100):
            if subprocess.run([docker, 'exec', app, 'test', '-e', '/tmp/ready'],
                              capture_output=True).returncode == 0:
                break
            time.sleep(.05)
        else:
            pytest.fail('Own cutover fixture did not install its signal handlers.')
        with psycopg.connect(os.environ['DATABASE_URL'], autocommit=True,
                             application_name='nis-cutover-external-fixture') as external:
            client_pid = external.execute('SELECT pg_backend_pid()').fetchone()[0]
            with pytest.raises(RuntimeError, match='Other database clients remain active'):
                with quiescent_product_database(docker, tested_image=image,
                        evidence=tmp_path/'cutover.json', app=app, database=source):
                    pytest.fail('A connected external client must block cutover.')
            assert external.execute('SELECT pg_backend_pid()').fetchone()[0] == client_pid
            assert external.execute('SHOW default_transaction_read_only').fetchone()[0] == 'off'
            resumed = _container_identity(docker, app)
            assert resumed['id'] == original['id'] and resumed['state'] == 'running'
    finally:
        current = _container_identity(docker, app)
        if current['state'] == 'running':
            subprocess.run([docker, 'stop', '--time', '10', original['id']],
                           check=True, stdout=subprocess.DEVNULL)
        subprocess.run([docker, 'rm', original['id']], check=True, stdout=subprocess.DEVNULL)
