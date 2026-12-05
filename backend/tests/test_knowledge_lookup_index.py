"""Scoped lookup index and v32 upgrade preserve canonical and derived values."""
from uuid import uuid4

from backend.nis.engineering.projects.project_context import activate_project, reset_project, current_project_id
from backend.nis.infrastructure.persistence.db import get_connection
from backend.nis.infrastructure.persistence.schema import ensure_schema, SCHEMA_VERSION, schema_status
from backend.nis.knowledge.postgres import PostgresVectorStore
from backend.nis.knowledge.postgres_graph import PostgresGraphStore
from backend.nis.workflow.services.service import WorkflowStatusService



def test_graph_object_lookup_uses_scoped_index_and_excludes_foreign_project():
    project = current_project_id()
    space = 'indexed-'+uuid4().hex
    store = PostgresVectorStore(space=space, dimensions=3)
    for offset in range(0, 5000, 32):
        store.add_many((str(number), [1,0,0], 'measurement '+str(number),
            {'object_id':'node-'+str(number), 'object_type':'Signal'})
            for number in range(offset, min(offset+32,5000)))
    token = activate_project('foreign-'+uuid4().hex)
    try:
        PostgresVectorStore(space=space, dimensions=3).add('foreign',[1,0,0],'PRIVATE FOREIGN',{'object_id':'node-2500','object_type':'Signal'})
    finally:
        reset_project(token)
    with get_connection() as connection:
        connection.execute('ANALYZE engineering_knowledge_vectors')
        plan = connection.execute(
            'EXPLAIN (ANALYZE, FORMAT JSON) SELECT text,metadata FROM engineering_knowledge_vectors '
            "WHERE project_id=%s AND space=%s AND metadata->>'object_id'=ANY(%s)",
            (project,space,['node-2500'])).fetchone()['QUERY PLAN'][0]['Plan']
    def plans(node):
        yield node
        for child in node.get('Plans',[]):
            yield from plans(child)
    assert any(node.get('Index Name') == 'idx_knowledge_object_scope' for node in plans(plan))
    nodes = PostgresGraphStore(store)._nodes(['node-2500','absent'])
    assert len(nodes) == 1 and nodes[0]['properties']['text'] == 'measurement 2500'
    assert nodes[0]['properties']['project_id'] == project


def test_v32_upgrade_and_repeat_keep_source_values_and_vector_contents():
    project = current_project_id()
    workflow = WorkflowStatusService(project)
    workflow.set_context({'engineering_wizard_settings': {'project_name':'Existing source','model_type':'custom'}})
    space = 'upgrade-'+uuid4().hex
    PostgresVectorStore(space=space,dimensions=3).add('original',[1,0,0],'Original source: pressure',
        {'object_id':'original-id','object_type':'Signal','source_sha256':'original-source-hash'})
    with get_connection() as connection:
        def values():
            return (connection.execute('SELECT context,parameters,topology,versions,statuses FROM engineering_workflow_projects WHERE project_id=%s',(project,)).fetchone(),
                connection.execute('SELECT embedding_id,embedding::text,text,metadata,lexical_text,search_text::text FROM engineering_knowledge_vectors WHERE project_id=%s AND space=%s',(project,space)).fetchall())
        before = values()
        with connection.transaction(force_rollback=True):
            connection.execute('DROP INDEX idx_knowledge_object_scope')
            connection.execute('DELETE FROM engineering_schema_migrations WHERE version > 32')
            connection.execute('INSERT INTO engineering_schema_migrations(version) VALUES(32) ON CONFLICT DO NOTHING')
            ensure_schema(connection)
            assert schema_status(connection) == {'ready':True,'version':SCHEMA_VERSION,'expected_version':SCHEMA_VERSION}
            assert values() == before
            oid = connection.execute("SELECT 'idx_knowledge_object_scope'::regclass::oid AS id").fetchone()['id']
            ensure_schema(connection)
            assert values() == before
            assert connection.execute("SELECT 'idx_knowledge_object_scope'::regclass::oid AS id").fetchone()['id'] == oid
