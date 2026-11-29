"""Own-container cutover fixtures, never canonical product container names."""
import os
import json
import subprocess
import time
from uuid import uuid4

import pytest

from backend.nis.infrastructure.persistence.db import get_connection, close_pool
from backend.nis.engineering.projects.project_context import current_project_id
from scripts.release.postgres_backup import (
    quiescent_product_database, backup_and_verify, _psql, _query, _container_identity)


@pytest.mark.parametrize('failure_phase', ['none', 'before_cutover', 'after_cutover'])
def test_cutover_preserves_sources_and_post_commit_data_on_activation_failure(tmp_path, failure_phase):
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
