"""Retain historical receipts while requiring new database-bound release proofs."""
from copy import deepcopy
import importlib.util
from pathlib import Path
import unittest
import tempfile
import json
import subprocess
from scripts.release import postgres_backup
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('pg_storage', ROOT/'scripts/release_storage.py')
storage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(storage)


def receipt():
    return {'status':'PASS', 'image_id':'sha256:'+'a'*64,
            'initial_source_sha256':'b'*64, 'verification_sha256':'c'*64,
            'release':{'source_sha256':'b'*64},
            'checks':[{'name':name,'exit_code':0} for name in storage.REQUIRED_CHECKS]}


class PostgresReleaseIdentityTests(unittest.TestCase):
    def test_database_build_identity_is_stable_across_checkout_line_endings(self):
        spec = importlib.util.spec_from_file_location('pg_image',ROOT/'scripts/postgres_image.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'Dockerfile'
            with patch.object(module,'DOCKERFILE',path):
                path.write_bytes(b'FROM pinned\nRUN extension\n')
                original = module.image_tag()
                path.write_bytes(b'FROM pinned\r\nRUN extension\r\n')
                self.assertEqual(original,module.image_tag())

    def test_historical_receipt_is_not_reclassified_by_new_database_requirements(self):
        self.assertTrue(storage.complete_pass(receipt()))

    def test_new_database_release_requires_immutable_database_identity(self):
        original = receipt()
        original.update(database_release_required=True, database_image_id='sha256:'+'d'*64,
                        database_extensions={'vector':'0.8.7'})
        self.assertTrue(storage.complete_pass(original))
        for key, value in [('database_image_id','mutable:tag'), ('database_extensions',{}),
                           ('database_extensions',{'vector':'unknown'})]:
            with self.subTest(field=key, value=value):
                altered = deepcopy(original)
                altered[key] = value
                self.assertFalse(storage.complete_pass(altered))


class PostgresRestoreReadinessTests(unittest.TestCase):
    """The init socket is accepting while the final TCP server is still starting."""

    def run_restore(self, output, *, final_server=True):
        docker, image = 'unit-docker', 'sha256:' + 'd' * 64
        state = {'tcp_probes': 0, 'tcp_ready': False, 'restores': 0, 'probes': []}
        fingerprints = {'hardware': {'columns': ['id', 'label'], 'rows': 2, 'sha256': 'c' * 64}}
        archive = b'UNIT-ONLY fake archive; real restoration is covered by the isolated SQL test.'

        def run(command, **kwargs):
            if command[1] == 'run':
                state['owned_name'] = command[command.index('--name') + 1]
            elif 'pg_isready' in command:
                state['probes'].append(command)
                tcp = '-h' in command and command[command.index('-h') + 1] == '127.0.0.1'
                if tcp:
                    state['tcp_probes'] += 1
                    state['tcp_ready'] = final_server and state['tcp_probes'] >= 3
                    return subprocess.CompletedProcess(command, 0 if state['tcp_ready'] else 2)
                # This transient socket result caused the real delivery failure.
                return subprocess.CompletedProcess(command, 0)
            elif command[1] == 'exec' and 'pg_dump' in command[-1]:
                kwargs['stdout'].write(archive)
            elif command[1] == 'exec' and 'pg_restore' in command[-1]:
                state['restores'] += 1
                if not state['tcp_ready']:
                    raise subprocess.CalledProcessError(1, command, stderr=b'FATAL: database system is starting up')
                self.assertIn('PGPASSWORD="$POSTGRES_PASSWORD"', command[-1])
                self.assertIn('-h 127.0.0.1 -p 5432', command[-1])
                self.assertEqual(kwargs['stdin'].read(), archive)
            elif command[1] == 'stop':
                self.assertEqual(command[-1], state['owned_name'])
            else:
                self.fail('Unexpected subprocess operation in restore fixture')
            return subprocess.CompletedProcess(command, 0)

        def listed(command, **kwargs):
            self.assertEqual(command, [docker, 'ps', '-aq', '--filter', 'name=^/' + state['owned_name'] + '$'])
            return ''

        with (patch.object(postgres_backup, 'database_fingerprints', return_value=fingerprints),
              patch.object(postgres_backup.subprocess, 'run', side_effect=run),
              patch.object(postgres_backup.subprocess, 'check_output', side_effect=listed),
              patch.object(postgres_backup.time, 'sleep')):
            if final_server:
                proof = postgres_backup.backup_and_verify(docker, 'nis-test-db-unit', image, output)
            else:
                with self.assertRaisesRegex(RuntimeError, 'restore server did not become ready'):
                    postgres_backup.backup_and_verify(docker, 'nis-test-db-unit', image, output)
                proof = json.loads((output / 'restore-receipt.json').read_text(encoding='utf8'))
        return state, proof

    def test_restore_waits_for_final_tcp_server_despite_ready_init_socket(self):
        with tempfile.TemporaryDirectory() as temp:
            state, proof = self.run_restore(Path(temp) / 'backup')
        self.assertEqual(state['tcp_probes'], 3)
        self.assertEqual(state['restores'], 1)
        self.assertEqual(proof['status'], 'RESTORE_VERIFIED')
        self.assertTrue(proof['restored_source_identity'])
        self.assertTrue(proof['own_restore_container_absent'])
        self.assertEqual(proof['restore_server'], {'transport': 'loopback_tcp', 'host': '127.0.0.1',
            'port': 5432, 'database': 'nis_restore', 'readiness_attempts': 3})
        self.assertTrue(all(command[command.index('-d') + 1] == 'nis_restore' for command in state['probes']))

    def test_unavailable_tcp_server_preserves_archive_and_cleans_only_owned_restore(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / 'backup'
            state, proof = self.run_restore(output, final_server=False)
            self.assertTrue((output / 'database.dump').is_file())
            self.assertTrue(proof['archive_sha256'])
        self.assertEqual(state['tcp_probes'], 120)
        self.assertEqual(state['restores'], 0)
        self.assertEqual(proof['status'], 'RESTORE_UNVERIFIED')
        self.assertEqual(proof['error_type'], 'RuntimeError')
        self.assertTrue(proof['own_restore_container_absent'])
