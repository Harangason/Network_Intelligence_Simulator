"""Regenerable PostgreSQL knowledge index over the canonical engineering model."""
from __future__ import annotations

import json
from pathlib import Path
from hashlib import sha256
from typing import Any

from backend.nis.knowledge import EngineeringContextBuilder, HybridRetrievalService, KnowledgeDocument
from backend.nis.knowledge.postgres import PostgresVectorStore, fingerprint
from backend.nis.knowledge.postgres_graph import PostgresGraphStore
from backend.nis.knowledge.embedding_roles import configured_embedding_role
from backend.nis.infrastructure.persistence.db import get_connection
from backend.nis.engineering.projects.project_context import current_project_id


class CanonicalKnowledgeService:
    ENTITY_TABLES = (
        ("HardwareNode", "engineering_hardware_nodes", ""),
        ("Function", "engineering_functions", ""),
        ("Interface", "engineering_interfaces", ", interface_type"),
        ("Message", "engineering_messages", ""),
        ("Signal", "engineering_signals", ""),
    )

    def __init__(self, *, transformer=None):
        self.transformer = transformer or configured_embedding_role()

    def _documents(self, connection, project):
        for object_type, table, extra_columns in self.ENTITY_TABLES:
            cursor = connection.execute(
                f"SELECT id,name,description,domain,source,review_state,approval_state,version,created_at"
                f"{extra_columns} FROM {table} WHERE project_id=%s "
                "AND lifecycle_state NOT IN ('deprecated','superseded') "
                "AND review_state<>'rejected' AND approval_state<>'rejected' ORDER BY id", (project,))
            for row in cursor:
                technology = row.get('interface_type')
                yield KnowledgeDocument(
                    object_id=str(row['id']), object_type=object_type,
                    text=' '.join(str(value) for value in (row.get('name'), row.get('description'),
                                  row.get('domain'), technology) if value),
                    source_id=str(row.get('source') or 'canonical_engineering_model'),
                    domain=row.get('domain'), technology=technology,
                    version=str(row.get('version') or 'v1'),
                    approval_state=str(row.get('approval_state') or 'draft'),
                    created_at=str(row.get('created_at') or ''),
                    knowledge_level='L4_APPROVED' if str(row.get('approval_state')).lower() == 'approved'
                        else 'L3_VALIDATED' if str(row.get('review_state')).lower() == 'reviewed' else 'L2_NORMALIZED',
                    source_quality=1.0 if str(row.get('source')).lower() == 'manual' else 0.75,
                    evidence=({'table': table, 'object_id': str(row['id']), 'version': row.get('version')},),
                    extra_metadata={'project_id': project})
        rows = connection.execute(
            "SELECT id,route_code,name,source,payload,destinations,route,timing,created_at "
            "FROM engineering_routing_entries WHERE project_id=%s AND approval_state='APPROVED' ORDER BY id",
            (project,))
        for row in rows:
            yield KnowledgeDocument(
                object_id=str(row['id']), object_type='RoutingEntry',
                text=' '.join(str(row.get(key) or '') for key in
                              ('route_code', 'name', 'source', 'payload', 'destinations', 'route', 'timing')),
                source_id='approved_route_history', approval_state='approved',
                created_at=str(row.get('created_at') or ''), knowledge_level='L4_APPROVED', source_quality=0.95,
                evidence=({'table': 'engineering_routing_entries', 'route_id': str(row['id'])},),
                extra_metadata={'project_id': project})

    def build(self) -> HybridRetrievalService:
        project = current_project_id()
        manifest = self.transformer.embedding_manifest()
        space = fingerprint(manifest)
        parser = sha256(Path(__file__).read_bytes()).hexdigest()
        with get_connection() as connection:
            connection.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                               ('engineering-project:' + project,))
            vectors = PostgresVectorStore(space=space, dimensions=manifest['dimensions'], connection=connection)
            vectors.assert_current(connection)
            row = connection.execute("SELECT revision FROM engineering_knowledge_epochs WHERE project_id=%s",
                                     (project,)).fetchone()
            revision = int(row['revision']) if row else 0
            vectors.source_epoch = revision
            generation = connection.execute(
                "SELECT revision,manifest FROM engineering_knowledge_generations WHERE project_id=%s AND space=%s",
                (project, space)).fetchone()
            binding = {**manifest, 'parser_sha256': parser, 'chunking': 'canonical-object-v1', 'space': space}
            if not generation or generation['revision'] != revision or generation['manifest'] != binding:
                old = {row['embedding_id']: row['metadata'].get('source_sha256') for row in connection.execute(
                    "SELECT embedding_id,metadata FROM engineering_knowledge_vectors WHERE project_id=%s AND space=%s",
                    (project, space))}
                for document in self._documents(connection, project):
                    metadata = document.metadata(self.transformer.model_name)
                    source_hash = fingerprint({'text': document.text, 'metadata': metadata})
                    metadata.update(source_sha256=source_hash, index_generation=revision,
                                    embedding_space=space, parser_sha256=parser, chunking='canonical-object-v1')
                    if old.get(document.embedding_id) == source_hash:
                        connection.execute(
                            "UPDATE engineering_knowledge_vectors SET metadata=%s::jsonb "
                            "WHERE project_id=%s AND space=%s AND embedding_id=%s",
                            (json.dumps(metadata, default=str), project, space, document.embedding_id))
                    else:
                        vectors.assert_current(connection)
                        vectors.add(document.embedding_id, self.transformer.embed([document.text])[0],
                                    document.text, metadata)
                connection.execute(
                    "DELETE FROM engineering_knowledge_vectors WHERE project_id=%s AND space=%s "
                    "AND metadata->>'index_generation' IS DISTINCT FROM %s", (project, space, str(revision)))
                connection.execute(
                    "INSERT INTO engineering_knowledge_generations(project_id,space,revision,manifest) "
                    "VALUES(%s,%s,%s,%s::jsonb) ON CONFLICT(project_id,space) DO UPDATE SET "
                    "revision=EXCLUDED.revision,manifest=EXCLUDED.manifest,updated_at=now()",
                    (project, space, revision, json.dumps(binding)))
        vectors = PostgresVectorStore(space=space, dimensions=manifest['dimensions'], source_epoch=revision)
        return HybridRetrievalService(vector_store=vectors, graph_store=PostgresGraphStore(vectors),
                                      transformer=self.transformer)

    def search(self, query: str, *, selected_object_ids: list[str] | None = None,
               filters: dict[str, Any] | None = None, limit: int = 20) -> dict[str, Any]:
        service = self.build()
        with service.vectors.read_scope():
            return self._search_in_scope(service, query, selected_object_ids=selected_object_ids,
                                         filters=filters, limit=limit)

    def _search_in_scope(self, service, query, *, selected_object_ids, filters, limit):
        items = service.retrieve(query, selected_object_ids=selected_object_ids, filters=filters,
                                 graph_depth=3, limit=limit)
        return {'query': query, 'items': items, 'count': len(items),
                'context': EngineeringContextBuilder().build(query, items, selected_object_ids=selected_object_ids),
                'index': {'space': service.vectors.space, 'generation': service.vectors.source_epoch,
                          'storage': 'postgresql-pgvector', 'embedding': self.transformer.embedding_manifest()},
                'pipeline': ['keyword', 'vector', 'metadata', 'graph', 'merge', 'deduplicate',
                             'rerank', 'graph_expand', 'context_build']}

    def subgraph(self, object_ids: list[str], *, depth: int = 2) -> dict[str, Any]:
        service = self.build()
        graph = service.graph.get_subgraph(object_ids, depth=depth)
        return {**graph, 'root_ids': object_ids, 'depth': depth}
