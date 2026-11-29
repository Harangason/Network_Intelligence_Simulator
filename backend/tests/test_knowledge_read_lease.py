"""Candidate only: run with the canonical isolated PostgreSQL test launcher.

Place in backend/tests before collection so the project DB/fixture guards apply.
These tests intentionally use a raw SQL writer to exercise the invalidation trigger,
not only the command-layer advisory lock. No production DSN is permitted.
"""
import threading
import time
from uuid import uuid4

import pytest

from backend.nis.engineering.knowledge import CanonicalKnowledgeService
from backend.nis.engineering.projects.project_context import activate_project, reset_project, current_project_id
from backend.nis.engineering.routing.retrieval import HybridRoutingRetriever
from backend.nis.infrastructure.persistence.db import get_connection
from backend.nis.knowledge.postgres import KnowledgeIndexUnavailable
from backend.nis.knowledge.transformers import LocalTransformerService


@pytest.fixture
def bound_project():
    token = activate_project('lease-sql-' + uuid4().hex)
    try:
        yield current_project_id()
    finally:
        reset_project(token)


def insert_node(project):
    with get_connection() as connection:
        return str(connection.execute(
            "INSERT INTO engineering_hardware_nodes(project_id,name,description) "
            "VALUES(%s,%s,%s) RETURNING id", (project, 'lease pressure sensor', 'original secret pressure')
        ).fetchone()['id'])


def invoke(kind, transformer, monkeypatch):
    if kind == 'search':
        return CanonicalKnowledgeService(transformer=transformer).search('pressure')
    monkeypatch.setattr('backend.nis.engineering.knowledge.configured_embedding_role', lambda: transformer)
    return HybridRoutingRetriever().retrieve(query='pressure', graph_paths=[], target_ids=[], limit=20)


@pytest.mark.parametrize('kind', ['search', 'routing'])
def test_raw_writer_waits_until_rerank_leaves_project_read_lease(kind, bound_project, monkeypatch):
    project = bound_project
    object_id = insert_node(project)
    entered = threading.Event()
    release = threading.Event()
    writer_started = threading.Event()
    writer_done = threading.Event()
    writer_pid = []
    errors = []
    result = []
    transformer = LocalTransformerService(64)
    original_rerank = transformer.rerank

    def gated_rerank(query, candidates, **kwargs):
        assert object_id in {item['object_id'] for item in candidates}
        entered.set()
        assert release.wait(10), 'Test failed to release reranker'
        return original_rerank(query, candidates, **kwargs)
    transformer.rerank = gated_rerank

    def reader():
        token = activate_project(project)
        try:
            result.append(invoke(kind, transformer, monkeypatch))
        except BaseException as error:
            errors.append(error)
        finally:
            reset_project(token)

    def writer():
        token = activate_project(project)
        try:
            with get_connection() as connection:
                writer_pid.append(connection.execute('SELECT pg_backend_pid() AS pid').fetchone()['pid'])
                writer_started.set()
                # Raw SQL deliberately bypasses RequestUnit; the trigger must lock.
                connection.execute("UPDATE engineering_hardware_nodes SET approval_state='rejected' WHERE project_id=%s AND id=%s", (project, object_id))
            writer_done.set()  # only after transaction commit
        except BaseException as error:
            errors.append(error)
        finally:
            reset_project(token)

    read_thread = threading.Thread(target=reader, daemon=True)
    write_thread = threading.Thread(target=writer, daemon=True)
    try:
        read_thread.start()
        assert entered.wait(10), 'Reranker was not reached'
        write_thread.start()
        assert writer_started.wait(10)
        deadline = time.monotonic() + 8
        blocked = False
        while time.monotonic() < deadline and not writer_done.is_set():
            with get_connection() as connection:
                blocked = bool(connection.execute('SELECT cardinality(pg_blocking_pids(%s)) > 0 AS blocked', (writer_pid[0],)).fetchone()['blocked'])
            if blocked:
                break
            time.sleep(.05)
        assert blocked and not writer_done.is_set(), 'Writer committed or did not block during rerank'
    finally:
        release.set()
        read_thread.join(15)
        if write_thread.ident is not None:
            write_thread.join(15)
    assert not read_thread.is_alive() and not write_thread.is_alive()
    assert not errors, errors
    assert writer_done.is_set() and result
    transformer.rerank = original_rerank
    assert object_id not in {item['object_id'] for item in CanonicalKnowledgeService(transformer=transformer).search('pressure')['items']}


@pytest.mark.parametrize('kind', ['search', 'routing'])
def test_committed_change_after_build_before_lease_never_reaches_reranker(kind, bound_project, monkeypatch):
    object_id = insert_node(bound_project)
    transformer = LocalTransformerService(64)
    reranked = []
    original_rerank = transformer.rerank
    def capture(query, candidates, **kwargs):
        reranked.extend(candidates)
        return original_rerank(query, candidates, **kwargs)
    transformer.rerank = capture
    original_build = CanonicalKnowledgeService.build
    def build_then_revoke(service):
        built = original_build(service)
        with get_connection() as connection:
            connection.execute("UPDATE engineering_hardware_nodes SET approval_state='rejected' WHERE project_id=%s AND id=%s", (bound_project, object_id))
        return built
    monkeypatch.setattr(CanonicalKnowledgeService, 'build', build_then_revoke)
    with pytest.raises(KnowledgeIndexUnavailable):
        invoke(kind, transformer, monkeypatch)
    assert not reranked, 'Stale candidate reached reranker after committed revocation'
