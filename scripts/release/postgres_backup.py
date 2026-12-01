"""Recoverable PostgreSQL backup, actual restore and source-data identity proof."""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import tempfile
import time


def _psql(docker, container):
    return [docker, 'exec', '-i', container, 'sh', '-c',
            'exec psql -X -q -v ON_ERROR_STOP=1 -At -F "\t" -U "$POSTGRES_USER" -d "$POSTGRES_DB"']


def _query(docker, container, sql):
    return subprocess.check_output(_psql(docker, container), input=sql.encode()).decode().splitlines()


def _identifier(value):
    return '"' + value.replace('"', '""') + '"'


def _container_identity(docker, name):
    value = subprocess.check_output([docker, 'inspect', name, '--format',
                                    '{{.Id}}|{{.Image}}|{{.State.Status}}'], text=True).strip()
    identity, image, state = value.split('|')
    return {'id': identity, 'image': image, 'state': state}


def _set_database_read_only(docker, container, value):
    if value not in {None, 'on', 'off'}:
        raise ValueError('Invalid database write-admission state.')
    setting = 'RESET default_transaction_read_only' if value is None else 'SET default_transaction_read_only TO ' + value
    sql = "SET default_transaction_read_only=off; SELECT format('ALTER DATABASE %I " + setting + "',current_database())\n\\gexec\n"
    _query(docker, container, sql)


class DatabaseCutover:
    def __init__(self, docker, app, database, tested_image, evidence):
        self.docker, self.app, self.database = docker, app, database
        self.tested_image, self.evidence = tested_image, Path(evidence)
        self.state, self.previous_setting = {}, None
        self.guarded = False
        self.owned_database_id = None
        self.source_lock = None
        self.data_cutover_committed = False

    def admit_replacement_database(self):
        current = _container_identity(self.docker, self.database)
        if current['image'] != self.tested_image or current['state'] != 'running':
            raise RuntimeError('Replacement database is not the tested running image.')
        self.owned_database_id = current['id']
        self.state['replacement_database'] = current

    def resume_database_writes(self, *, commit_cutover=False):
        current = _container_identity(self.docker, self.database)
        if current['id'] != self.owned_database_id:
            raise RuntimeError('Database owner changed during cutover; no settings were overwritten.')
        if commit_cutover and not self.state.get('replacement_database'):
            raise RuntimeError('The tested replacement database has not been admitted.')
        if self.source_lock is not None:
            replaced = current['id'] != self.state['original_database']['id']
            self.source_lock.release(allow_disconnected=replaced)
            self.source_lock = None
        _set_database_read_only(self.docker, current['id'], self.previous_setting)
        self.guarded = False
        self.state['write_admission_restored'] = True
        if commit_cutover:
            self.data_cutover_committed = True
            self.state.update(data_cutover_committed=True,
                recovery_policy='PRESERVE_LIVE_VOLUME; NEVER_RESTORE_PRE_CUTOVER_DUMP_OVER_ADMITTED_COMMITS')

    def assert_backup_current(self, proof):
        self.source_lock.assert_held()
        current = _container_identity(self.docker, self.database)
        if current['id'] != self.owned_database_id:
            raise RuntimeError('Database identity changed after backup; no replacement is allowed.')
        expected = proof['source_fingerprints']
        projection = {table: item['columns'] for table, item in expected.items()}
        if database_fingerprints(self.docker, current['id'], projection=projection) != expected:
            raise RuntimeError('Canonical values changed after backup; no replacement is allowed.')
        if _query(self.docker, current['id'], 'SHOW default_transaction_read_only;') != ['on']:
            raise RuntimeError('Database write-admission guard changed before cutover.')
        self.state['backup_matches_cutover_source'] = True


class SourceReadLock:
    """A live SHARE-lock transaction: reads work, all source-table writers wait.

    Unlike default_transaction_read_only this also constrains privileged clients
    that explicitly enable writes. The lease survives through the old DB stop.
    """
    def __init__(self, docker, container):
        self.docker, self.container = docker, container
        self.errors = tempfile.TemporaryFile()
        self.process = subprocess.Popen(_psql(docker, container), stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=self.errors)
        sql = ("SET default_transaction_read_only=off; BEGIN; SET lock_timeout='30s'; "
               "SET idle_in_transaction_session_timeout='15min';\n"
               "SELECT format('LOCK TABLE %I.%I IN SHARE MODE',schemaname,tablename) "
               "FROM pg_tables WHERE schemaname='public' ORDER BY tablename\n\\gexec\n"
               "SELECT json_build_object('status','SOURCE_LOCKED','pid',pg_backend_pid())::text;\n")
        self.process.stdin.write(sql.encode()); self.process.stdin.flush()
        marker = self.process.stdout.readline()
        try:
            self.marker = json.loads(marker)
            if self.marker['status'] != 'SOURCE_LOCKED':
                raise ValueError('Missing source lock marker.')
        except Exception:
            self.release(allow_disconnected=True)
            raise RuntimeError('Canonical source-table write lease could not be acquired.')

    def assert_held(self):
        if self.process.poll() is not None:
            raise RuntimeError('Source write lease was lost before database cutover.')
        rows = _query(self.docker, self.container,
            f"SELECT count(*) FROM pg_locks WHERE pid={int(self.marker['pid'])} "
            "AND mode='ShareLock' AND granted AND relation IS NOT NULL;")
        if not rows or int(rows[0]) < 1:
            raise RuntimeError('Source write lease no longer owns table locks.')

    def release(self, *, allow_disconnected=False):
        try:
            if self.process.poll() is None:
                try:
                    self.process.stdin.write(b'ROLLBACK;\n\\q\n'); self.process.stdin.flush()
                except BrokenPipeError:
                    if not allow_disconnected:
                        raise
            code = self.process.wait(timeout=10)
            if code and not allow_disconnected:
                raise RuntimeError('Source write lease ended unexpectedly.')
        finally:
            if self.process.stdin:
                try:
                    self.process.stdin.close()
                except BrokenPipeError:
                    if not allow_disconnected:
                        raise
            self.process.stdout.close()
            self.errors.close()


@contextmanager
def quiescent_product_database(docker, *, tested_image, evidence,
                               app='NetworkIS', database='NetworkIS-db'):
    """Stop the exact existing app and deny new DB writes through backup/cutover.

    Other client sessions are a blocker, never terminated by this helper. A failed
    preflight restores only the exact original app/container and DB configuration.
    """
    guard = DatabaseCutover(docker, app, database, tested_image, evidence)
    original_app = _container_identity(docker, app)
    original_database = _container_identity(docker, database)
    guard.owned_database_id = original_database['id']
    guard.state.update(original_app=original_app, original_database=original_database, status='QUIESCING')
    try:
        if original_app['state'] == 'running':
            subprocess.run([docker, 'stop', '--time', '60', original_app['id']],
                           stdout=subprocess.DEVNULL, check=True)
        if _container_identity(docker, app)['id'] != original_app['id']:
            raise RuntimeError('Production app identity changed during quiescence.')
        clients = _query(docker, database, "SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() "
                         "AND backend_type='client backend' AND pid<>pg_backend_pid();")
        if clients != ['0']:
            raise RuntimeError('Other database clients remain active; no cutover is allowed.')
        settings = _query(docker, database, "SELECT value FROM pg_db_role_setting,unnest(setconfig) value "
                          "WHERE setdatabase=(SELECT oid FROM pg_database WHERE datname=current_database()) "
                          "AND setrole=0 AND value LIKE 'default_transaction_read_only=%';")
        guard.previous_setting = settings[0].split('=', 1)[1] if settings else None
        guard.state['previous_database_read_only'] = guard.previous_setting
        _set_database_read_only(docker, database, 'on')
        guard.guarded = True
        clients = _query(docker, database, "SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() "
                         "AND backend_type='client backend' AND pid<>pg_backend_pid();")
        if clients != ['0']:
            raise RuntimeError('A foreign database client connected during write quiescence.')
        guard.source_lock = SourceReadLock(docker, original_database['id'])
        guard.source_lock.assert_held()
        guard.state.update(status='QUIESCENT', original_app_stopped=True,
                           new_session_default_read_only=True, other_client_sessions=0,
                           source_table_lock=guard.source_lock.marker)
        yield guard
        if guard.guarded:
            raise RuntimeError('Cutover did not restore the original database write-admission setting.')
        guard.state['status'] = 'CUTOVER_COMPLETE'
    except Exception as error:
        guard.state.update(status='ACTIVATION_FAILED_KEEP_LIVE_DATABASE' if guard.data_cutover_committed
                           else 'CUTOVER_FAILED', error_type=type(error).__name__)
        raise
    finally:
        try:
            if guard.guarded:
                guard.resume_database_writes()
            current_app = _container_identity(docker, app)
            if (guard.state['status'] != 'CUTOVER_COMPLETE' and current_app['id'] == original_app['id']
                    and original_app['state'] == 'running' and current_app['state'] != 'running'):
                subprocess.run([docker, 'start', original_app['id']], stdout=subprocess.DEVNULL, check=True)
                guard.state['original_app_resumed'] = True
        finally:
            guard.evidence.parent.mkdir(parents=True, exist_ok=True)
            guard.evidence.write_text(json.dumps(guard.state, indent=2)+'\n', encoding='utf8')


def database_fingerprints(docker, container, *, projection=None):
    """Hash row multisets without writing row values to reports or stdout."""
    if projection is None:
        rows = _query(docker, container,
            "SELECT table_name||chr(9)||column_name FROM information_schema.columns "
            "WHERE table_schema='public' AND table_name IN "
            "(SELECT tablename FROM pg_tables WHERE schemaname='public') "
            "ORDER BY table_name,ordinal_position;")
        projection = {}
        for row in rows:
            table, column = row.split('\t', 1)
            projection.setdefault(table, []).append(column)
    result, queries = {}, []
    for table, columns in sorted(projection.items()):
        selected = ','.join(_identifier(column) for column in columns)
        literal = "'" + table.replace("'", "''") + "'"
        queries.append('SELECT ' + literal + '::text AS table_name,to_jsonb(t)::text AS row_data FROM '
                       '(SELECT ' + selected + ' FROM public.' + _identifier(table) + ') t')
        result[table] = {'columns': columns, 'rows': 0, 'sha256': hashlib.sha256()}
    if not queries:
        return {}
    sql = "SET timezone='UTC'; " + ' UNION ALL '.join(queries) + ' ORDER BY table_name,row_data;'
    with tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(_psql(docker, container), stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=errors)
        process.stdin.write(sql.encode()); process.stdin.close()
        for line in process.stdout:
            table, row = line.split(b'\t', 1)
            item = result[table.decode()]
            item['sha256'].update(row); item['rows'] += 1
        process.stdout.close()
        if process.wait():
            raise RuntimeError('PostgreSQL source fingerprint failed; row values are omitted.')
    for item in result.values():
        item['sha256'] = item['sha256'].hexdigest()
    return result


def backup_and_verify(docker, source_container, database_image, output, *, migrate=False):
    """No source mutation. A changed source snapshot fails before deployment."""
    if not re.fullmatch(r'sha256:[0-9a-f]{64}', database_image):
        raise ValueError('An immutable tested database image ID is required.')
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    before = database_fingerprints(docker, source_container)
    archive = output / 'database.dump'
    with archive.open('xb') as stream:
        subprocess.run([docker, 'exec', source_container, 'sh', '-c',
                        'exec pg_dump -Fc -U "$POSTGRES_USER" -d "$POSTGRES_DB"'],
                       stdout=stream, check=True)
    after = database_fingerprints(docker, source_container)
    if before != after:
        raise RuntimeError('Source database changed during backup; no production replacement is allowed.')
    name = 'nis-restore-' + secrets.token_hex(6)
    environment = {**os.environ, 'POSTGRES_PASSWORD': secrets.token_hex(24)}
    started = False
    with archive.open('rb') as stream:
        archive_hash = hashlib.file_digest(stream, 'sha256').hexdigest()
    proof = {'status': 'RESTORE_UNVERIFIED', 'source_container': source_container,
             'database_image_id': database_image, 'archive': str(archive),
             'archive_sha256': archive_hash,
             'source_fingerprints': before}
    try:
        subprocess.run([docker, 'run', '-d', '--rm', '--name', name, '--network', 'none',
                        '--label', 'networkis.test=disposable', '--tmpfs', '/var/lib/postgresql/data',
                        '-e', 'POSTGRES_USER=nis_restore', '-e', 'POSTGRES_DB=nis_restore',
                        '-e', 'POSTGRES_PASSWORD', database_image], env=environment,
                       stdout=subprocess.DEVNULL, check=True)
        started = True
        for readiness_attempt in range(120):
            if subprocess.run([docker, 'exec', name, 'pg_isready', '-h', '127.0.0.1',
                               '-p', '5432', '-U', 'nis_restore', '-d', 'nis_restore'],
                              capture_output=True).returncode == 0:
                proof['restore_server'] = {'transport': 'loopback_tcp', 'host': '127.0.0.1',
                    'port': 5432, 'database': 'nis_restore', 'readiness_attempts': readiness_attempt + 1}
                break
            time.sleep(.5)
        else:
            raise RuntimeError('Isolated PostgreSQL restore server did not become ready.')
        with archive.open('rb') as stream:
            subprocess.run([docker, 'exec', '-i', name, 'sh', '-c',
                'PGPASSWORD="$POSTGRES_PASSWORD" exec pg_restore -h 127.0.0.1 -p 5432 --no-owner --no-acl --exit-on-error -U "$POSTGRES_USER" -d "$POSTGRES_DB"'],
                stdin=stream, check=True)
        projection = {table: item['columns'] for table, item in before.items()}
        restored = database_fingerprints(docker, name, projection=projection)
        if restored != before:
            raise RuntimeError('Restored canonical data differs from the source snapshot.')
        proof['restored_source_identity'] = True
        if migrate:
            from backend.nis.infrastructure.persistence.schema import MIGRATION_STATEMENTS, KNOWLEDGE_MIGRATION, SCHEMA_VERSION
            sql = 'BEGIN;\n' + ';\n'.join((*MIGRATION_STATEMENTS, *KNOWLEDGE_MIGRATION))
            sql += f';\nINSERT INTO engineering_schema_migrations(version) VALUES({SCHEMA_VERSION}) ON CONFLICT DO NOTHING; COMMIT;'
            subprocess.run(_psql(docker, name), input=sql.encode(), stdout=subprocess.DEVNULL, check=True)
            derived = {'engineering_schema_migrations', 'engineering_knowledge_epochs',
                       'engineering_knowledge_vectors', 'engineering_knowledge_generations'}
            source_projection = {table: columns for table, columns in projection.items() if table not in derived}
            expected = {table: value for table, value in before.items() if table not in derived}
            if database_fingerprints(docker, name, projection=source_projection) != expected:
                raise RuntimeError('Migration changed existing source values; review before production delivery.')
            proof['migration_preserves_source_values'] = True
        proof['status'] = 'RESTORE_VERIFIED'
    except Exception as error:
        proof['error_type'] = type(error).__name__
        raise
    finally:
        try:
            if started:
                subprocess.run([docker, 'stop', '--time', '30', name], stdout=subprocess.DEVNULL, check=True)
                for _ in range(60):
                    listed = subprocess.check_output([docker, 'ps', '-aq', '--filter', 'name=^/' + name + '$'], text=True).strip()
                    if not listed:
                        break
                    time.sleep(.25)
                else:
                    raise RuntimeError('Own restore-container cleanup is not positively verified.')
                proof['own_restore_container_absent'] = True
        except Exception:
            proof['status'] = 'CLEANUP_UNVERIFIED'
            raise
        finally:
            (output / 'restore-receipt.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf8')
    return proof
