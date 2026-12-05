"""Project-scoped, regenerable pgvector and full-text index, not a model registry."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from hashlib import sha256
import json
from math import isfinite
from typing import Any

from backend.nis.engineering.projects.project_context import current_project_id
from backend.nis.infrastructure.persistence.db import get_connection
from backend.nis.knowledge.stores import VectorStore


class KnowledgeIndexUnavailable(RuntimeError):
    """An index cannot currently prove its source or model-space binding."""


def fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                             separators=(",", ":"), default=str).encode()).hexdigest()


class PostgresVectorStore(VectorStore):
    """Every operation uses the caller's current server-authorized project scope.

    A model-space fingerprint includes dimensions, algorithm and vocabulary.
    Exact cosine search is intentional: it preserves recall under project and
    metadata filters. An ANN index must be admitted by a separate recall check.
    """

    def __init__(self, *, space: str, dimensions: int, connection=None, source_epoch=None, source_manifest=None):
        if not space or dimensions < 1:
            raise ValueError("A bound embedding space and dimension are required.")
        self.project_id = current_project_id()
        self.space, self.dimensions = space, dimensions
        self.connection = connection
        self.source_epoch = source_epoch
        self.source_manifest = source_manifest
        self._read_connection = ContextVar('knowledge_read_connection', default=None)

    @contextmanager
    def read_scope(self):
        """Serialize source commits with the complete model/response handoff."""
        if current_project_id() != self.project_id:
            raise KnowledgeIndexUnavailable('Knowledge index scope changed before model handoff.')
        active = self.connection or self._read_connection.get()
        if active is not None:
            self.assert_current(active)
            yield
            self.assert_current(active)
            return
        with get_connection() as connection:
            connection.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                               ('engineering-project:' + self.project_id,))
            self.assert_current(connection)
            token = self._read_connection.set(connection)
            try:
                yield
                self.assert_current(connection)
            finally:
                self._read_connection.reset(token)

    def assert_current(self, connection):
        if connection.execute("SELECT 1 FROM engineering_deleted_projects WHERE project_id=%s",
                              (self.project_id,)).fetchone():
            raise KnowledgeIndexUnavailable("The canonical project has been deleted.")
        if self.source_epoch is not None:
            row = connection.execute("SELECT revision FROM engineering_knowledge_epochs WHERE project_id=%s",
                                     (self.project_id,)).fetchone()
            if (int(row['revision']) if row else 0) != self.source_epoch:
                raise KnowledgeIndexUnavailable("Canonical sources changed; refresh the knowledge index.")
        if self.source_manifest is not None:
            row = connection.execute('SELECT manifest FROM engineering_knowledge_generations WHERE project_id=%s AND space=%s',
                                     (self.project_id,self.space)).fetchone()
            if not row or row['manifest'] != self.source_manifest:
                raise KnowledgeIndexUnavailable('Knowledge catalog or source generation changed; refresh the index.')

    @contextmanager
    def _connection(self):
        if current_project_id() != self.project_id:
            raise KnowledgeIndexUnavailable("Knowledge index scope changed; rebuild the service.")
        bound = self.connection or self._read_connection.get()
        if bound is not None:
            self.assert_current(bound)
            yield bound
            self.assert_current(bound)
        else:
            with get_connection() as connection:
                self.assert_current(connection)
                yield connection
                self.assert_current(connection)

    def _vector(self, vector):
        values = [float(value) for value in vector]
        if len(values) != self.dimensions or not all(isfinite(value) for value in values):
            raise ValueError("Embedding dimensions or finite values do not match this model space.")
        return "[" + ",".join(str(value) for value in values) + "]"

    @staticmethod
    def _record(row):
        result = dict(row)
        if "embedding" in result:
            result["vector"] = json.loads(str(result.pop("embedding")))
        return result

    def add(self, embedding_id, vector, text, metadata):
        from backend.nis.knowledge.semantic_vocabulary import retrieval_tokens
        metadata = dict(metadata)
        if metadata.get("project_id", self.project_id) != self.project_id:
            raise ValueError("Foreign project metadata is forbidden.")
        metadata["project_id"] = self.project_id
        with self._connection() as connection:
            row = connection.execute(
                "INSERT INTO engineering_knowledge_vectors "
                "(project_id, space, embedding_id, embedding, text, metadata, lexical_text) "
                "VALUES (%s,%s,%s,%s::vector,%s,%s::jsonb,%s) "
                "ON CONFLICT (project_id,space,embedding_id) DO UPDATE SET "
                "embedding=EXCLUDED.embedding,text=EXCLUDED.text,metadata=EXCLUDED.metadata,lexical_text=EXCLUDED.lexical_text "
                "RETURNING embedding_id,embedding::text,text,metadata",
                (self.project_id, self.space, str(embedding_id), self._vector(vector),
                 str(text), json.dumps(metadata, default=str),' '.join(retrieval_tokens(str(text))))).fetchone()
            return self._record(row)

    def add_many(self, entries):
        """Atomically upsert validated vectors in one project-bound operation.

        Duplicate IDs retain the last supplied value, as repeated add() does.
        """
        from backend.nis.knowledge.semantic_vocabulary import retrieval_tokens

        by_id = {}
        for embedding_id, vector, text, metadata in entries:
            metadata = dict(metadata)
            if metadata.get("project_id", self.project_id) != self.project_id:
                raise ValueError("Foreign project metadata is forbidden.")
            metadata["project_id"] = self.project_id
            identifier = str(embedding_id)
            value = str(text)
            by_id[identifier] = {
                "embedding_id": identifier,
                "embedding": self._vector(vector),
                "text": value,
                "metadata": json.loads(json.dumps(metadata, default=str)),
                "lexical_text": " ".join(retrieval_tokens(value)),
            }
        with self._connection() as connection:
            # Keep all writes and the final authority check within a savepoint,
            # including when the caller supplied an already active transaction.
            with connection.transaction():
                if by_id:
                    connection.execute(
                        "INSERT INTO engineering_knowledge_vectors "
                        "(project_id,space,embedding_id,embedding,text,metadata,lexical_text) "
                        "SELECT %s,%s,row.embedding_id,row.embedding::vector,row.text,row.metadata,row.lexical_text "
                        "FROM jsonb_to_recordset(%s::jsonb) AS row(embedding_id text,embedding text,"
                        "text text,metadata jsonb,lexical_text text) "
                        "ON CONFLICT (project_id,space,embedding_id) DO UPDATE SET "
                        "embedding=EXCLUDED.embedding,text=EXCLUDED.text,metadata=EXCLUDED.metadata,"
                        "lexical_text=EXCLUDED.lexical_text",
                        (self.project_id, self.space, json.dumps(list(by_id.values()), default=str)))
                self.assert_current(connection)
        return len(by_id)

    def update(self, embedding_id, *, vector=None, text=None, metadata=None):
        with self._connection() as connection:
            row = connection.execute(
                "SELECT embedding_id,embedding::text,text,metadata FROM engineering_knowledge_vectors "
                "WHERE project_id=%s AND space=%s AND embedding_id=%s FOR UPDATE",
                (self.project_id, self.space, embedding_id)).fetchone()
            if not row:
                raise KeyError(embedding_id)
            old = self._record(row)
            bound = PostgresVectorStore(space=self.space, dimensions=self.dimensions,
                                        connection=connection, source_epoch=self.source_epoch)
            return bound.add(embedding_id, vector if vector is not None else old["vector"],
                             text if text is not None else old["text"], {**old["metadata"], **(metadata or {})})

    def delete(self, embedding_id):
        with self._connection() as connection:
            return bool(connection.execute(
                "DELETE FROM engineering_knowledge_vectors WHERE project_id=%s AND space=%s "
                "AND embedding_id=%s RETURNING embedding_id",
                (self.project_id, self.space, embedding_id)).fetchone())

    def _search(self, *, filters, limit, vector=None, query=None):
        limit = max(0, min(int(limit), 1000))
        with self._connection() as connection:
            params: list[Any] = [self.project_id, self.space, json.dumps(filters or {})]
            where = "project_id=%s AND space=%s AND metadata @> %s::jsonb"
            if vector is not None:
                encoded = self._vector(vector)
                if not any(float(value) for value in vector):
                    return []
                select = "1-(embedding <=> %s::vector) AS score"
                params.insert(0, encoded)
                order = "embedding <=> %s::vector, embedding_id"
                params.append(encoded)
            elif query is not None:
                select = "ts_rank_cd(search_text,websearch_to_tsquery('simple',%s)) AS score"
                params.insert(0, query)
                where += " AND search_text @@ websearch_to_tsquery('simple',%s)"
                params.append(query)
                order = "score DESC, embedding_id"
            else:
                select, order = "0.0 AS score", "embedding_id"
            params.append(limit)
            rows = connection.execute(
                f"SELECT embedding_id,text,metadata,{select} FROM engineering_knowledge_vectors "
                f"WHERE {where} ORDER BY {order} LIMIT %s", params).fetchall()
            return [self._record(row) for row in rows]

    def search(self, vector, *, limit=20, filters=None):
        return self._search(vector=vector, limit=limit, filters=filters)

    def search_by_metadata(self, filters, *, limit=100):
        return self._search(filters=filters, limit=limit)

    def search_keywords(self, query, *, limit=100, filters=None):
        from backend.nis.knowledge.semantic_vocabulary import retrieval_tokens
        terms = retrieval_tokens(query)
        return self._search(query=' '.join(terms), filters=filters, limit=limit) if terms else []
