"""F-only candidate; execute only via canonical isolated PostgreSQL launcher."""
from uuid import uuid4
import pytest
from psycopg.types.json import Jsonb
from backend.nis.engineering.projects.project_context import activate_project, current_project_id, reset_project
from backend.nis.infrastructure.persistence.db import get_connection
from backend.nis.knowledge.postgres import PostgresVectorStore, KnowledgeIndexUnavailable



def rows(space):
    with get_connection() as connection:
        return connection.execute(
            "SELECT embedding_id,embedding::text AS embedding,text,metadata,lexical_text "
            "FROM engineering_knowledge_vectors WHERE project_id=%s AND space=%s ORDER BY embedding_id",
            (current_project_id(), space)).fetchall()


def test_many_matches_sequential_including_duplicate_and_keyword():
    a, b = 'seq-' + uuid4().hex, 'batch-' + uuid4().hex
    entries = [('one',[1,0,0],'alte Quelle',{'domain':'lab'}),
               ('two',[0,1,0],'Druck prüfen',{'domain':'lab'}),
               ('one',[0,0,1],'Temperatur messen',{'domain':'lab'})]
    sequential, batch = PostgresVectorStore(space=a,dimensions=3), PostgresVectorStore(space=b,dimensions=3)
    for entry in entries: sequential.add(*entry)
    assert batch.add_many(entries) == 2
    assert rows(a) == rows(b)
    assert [r['embedding_id'] for r in sequential.search_keywords('temperatur')] == ['one']
    assert [r['embedding_id'] for r in batch.search_keywords('temperatur')] == ['one']


@pytest.mark.parametrize('bad', [
    ('bad',[1,2], 'invalid dimension', {}),
    ('bad',[float('nan'),0,0], 'invalid finite', {}),
    ('bad',[1,0,0], 'foreign project', {'project_id':'definitely-foreign'}),
])
def test_late_invalid_row_has_no_partial_writes(bad):
    space='invalid-'+uuid4().hex
    store=PostgresVectorStore(space=space,dimensions=3)
    with pytest.raises(ValueError):
        store.add_many([('good',[1,0,0],'good',{}),bad])
    assert rows(space) == []


def test_database_error_rolls_back_whole_batch_even_when_caught():
    space='db-error-'+uuid4().hex
    with get_connection() as connection:
        store=PostgresVectorStore(space=space,dimensions=3,connection=connection)
        with pytest.raises(Exception):
            store.add_many([('good',[1,0,0],'good',{}),('bad',[1,0,0],'bad\x00text',{})])
        assert connection.execute('SELECT count(*) AS n FROM engineering_knowledge_vectors WHERE project_id=%s AND space=%s',
                                  (current_project_id(),space)).fetchone()['n'] == 0


def test_post_write_authority_failure_rolls_back_savepoint(monkeypatch):
    space='guard-'+uuid4().hex
    with get_connection() as connection:
        store=PostgresVectorStore(space=space,dimensions=3,connection=connection)
        original=store.assert_current
        calls=[]
        def guard(c):
            calls.append(None)
            if len(calls)==2: raise KnowledgeIndexUnavailable('changed during write')
            return original(c)
        monkeypatch.setattr(store,'assert_current',guard)
        with pytest.raises(KnowledgeIndexUnavailable): store.add_many([('one',[1,0,0],'source',{})])
        assert connection.execute('SELECT count(*) AS n FROM engineering_knowledge_vectors WHERE project_id=%s AND space=%s',
                                  (current_project_id(),space)).fetchone()['n'] == 0


def test_scope_and_same_transaction_epoch_manifest_changes_deny_reuse():
    project=current_project_id();space='epoch-'+uuid4().hex;manifest={'test':'bound'}
    with get_connection() as connection:
        current=connection.execute('SELECT revision FROM engineering_knowledge_epochs WHERE project_id=%s',(project,)).fetchone()
        epoch=int(current['revision']) if current else 0
        connection.execute('INSERT INTO engineering_knowledge_generations(project_id,space,revision,manifest) VALUES (%s,%s,%s,%s)',
                           (project,space,epoch,Jsonb(manifest)))
        store=PostgresVectorStore(space=space,dimensions=3,connection=connection,source_epoch=epoch,source_manifest=manifest)
        store.add_many([('first',[1,0,0],'first',{})])
        token=activate_project('other-'+uuid4().hex)
        try:
            with pytest.raises(KnowledgeIndexUnavailable,match='scope'):store.add_many([('foreign',[1,0,0],'x',{})])
        finally:reset_project(token)
        with connection.transaction():
            connection.execute('UPDATE engineering_knowledge_generations SET manifest=%s WHERE project_id=%s AND space=%s',
                               (Jsonb({'changed':True}),project,space))
            with pytest.raises(KnowledgeIndexUnavailable):store.add_many([('stale-manifest',[1,0,0],'x',{})])
            connection.execute('UPDATE engineering_knowledge_generations SET manifest=%s WHERE project_id=%s AND space=%s',
                               (Jsonb(manifest),project,space))
        with pytest.raises(RuntimeError,match='rollback'):
            with connection.transaction():
                connection.execute('INSERT INTO engineering_knowledge_epochs(project_id,revision) VALUES(%s,%s) '
                                   'ON CONFLICT(project_id) DO UPDATE SET revision=EXCLUDED.revision',(project,epoch+1))
                with pytest.raises(KnowledgeIndexUnavailable):store.add_many([('stale-epoch',[1,0,0],'x',{})])
                raise RuntimeError('rollback')
        store.add_many([('after-rollback',[0,1,0],'after',{})])
        ids={row['embedding_id'] for row in connection.execute(
            'SELECT embedding_id FROM engineering_knowledge_vectors WHERE project_id=%s AND space=%s',(project,space)).fetchall()}
        assert ids == {'first','after-rollback'}


@pytest.mark.parametrize('change', ['epoch', 'manifest'])
def test_actual_authority_change_after_sql_rolls_back_batch(change, monkeypatch):
    project = current_project_id()
    space = 'mid-batch-'+uuid4().hex
    manifest = {'source': 'bound'}
    with get_connection() as connection:
        row = connection.execute('SELECT revision FROM engineering_knowledge_epochs WHERE project_id=%s', (project,)).fetchone()
        epoch = int(row['revision']) if row else 0
        connection.execute('INSERT INTO engineering_knowledge_epochs(project_id,revision) VALUES(%s,%s) ON CONFLICT(project_id) DO NOTHING', (project,epoch))
        connection.execute('INSERT INTO engineering_knowledge_generations(project_id,space,revision,manifest) VALUES(%s,%s,%s,%s)', (project,space,epoch,Jsonb(manifest)))
        store = PostgresVectorStore(space=space, dimensions=3, connection=connection,
                                    source_epoch=epoch, source_manifest=manifest)
        original = store.assert_current
        calls = []
        def mutate_after_write(c):
            calls.append(None)
            if len(calls) == 2:
                if change == 'epoch':
                    c.execute('UPDATE engineering_knowledge_epochs SET revision=revision+1 WHERE project_id=%s', (project,))
                else:
                    c.execute('UPDATE engineering_knowledge_generations SET manifest=%s WHERE project_id=%s AND space=%s', (Jsonb({'source':'changed'}),project,space))
            original(c)
        monkeypatch.setattr(store, 'assert_current', mutate_after_write)
        with pytest.raises(KnowledgeIndexUnavailable):
            store.add_many([('one',[1,0,0],'private source',{})])
        assert connection.execute('SELECT count(*) AS n FROM engineering_knowledge_vectors WHERE project_id=%s AND space=%s', (project,space)).fetchone()['n'] == 0
        original(connection)  # The failed savepoint restored both data and authority.
