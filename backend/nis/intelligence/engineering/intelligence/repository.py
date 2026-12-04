"""Persistence for governed optimization proposals."""

from __future__ import annotations

from typing import Any
from contextlib import nullcontext

from psycopg.types.json import Jsonb

from backend.nis.infrastructure.persistence.db import get_connection
from backend.nis.domain.vocabulary import EngineeringValidationError
from backend.nis.infrastructure.persistence.repository import NotFoundError

PROPOSAL_STATUSES = (
    "PROPOSED",
    "UNDER_REVIEW",
    "ACCEPTED",
    "REJECTED",
    "APPLIED_AS_DRAFT",
    "SUPERSEDED",
)


def create_optimization_proposal(project_id: str, data: dict[str, Any], *, connection=None, trusted_experience=False) -> dict[str, Any]:
    if data.get('category') == 'ENGINEERING_KNOWLEDGE':
        from backend.nis.engineering.knowledge import validate_knowledge_source
        from backend.nis.engineering.projects.project_context import current_project_id
        if project_id != current_project_id():
            raise EngineeringValidationError('Fremde Projektquelle ist nicht zulässig.')
        source = validate_knowledge_source((data.get('provenance') or {}).get('knowledge_source') or {})
        binding = (data.get('provenance') or {}).get('phase2_experience')
        if source['source_uri'].startswith('urn:nis:experience:') != bool(trusted_experience) or bool(binding) != bool(trusted_experience):
            raise EngineeringValidationError('Erfahrungsquelle benötigt eine serverseitige Results-Bindung.')
        data = {**data,'provenance':{**(data.get('provenance') or {}),'knowledge_source':source}}
    required = ("category", "problem", "recommendation")
    missing = [field for field in required if not str(data.get(field) or "").strip()]
    if missing:
        raise EngineeringValidationError(f"Pflichtfelder fehlen: {', '.join(missing)}")
    with (nullcontext(connection) if connection is not None else get_connection()) as connection:
        row = connection.execute(
            """
            INSERT INTO engineering_optimization_proposals
                (project_id, source_snapshot_id, category, problem, affected_objects,
                 recommendation, expected_impact, evidence, graph_context, rag_context,
                 confidence, priority, implementation_effort, provenance)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING *
            """,
            (
                project_id,
                data.get("source_snapshot_id"),
                str(data["category"]),
                str(data["problem"]),
                Jsonb(data.get("affected_objects") or []),
                str(data["recommendation"]),
                Jsonb(data.get("expected_impact") or {}),
                Jsonb(data.get("evidence") or []),
                Jsonb(data.get("graph_context") or []),
                Jsonb(data.get("rag_context") or []),
                data.get("confidence"),
                max(0, min(100, int(data.get("priority") or 50))),
                str(data.get("implementation_effort") or "MEDIUM").upper(),
                Jsonb(data.get("provenance") or {}),
            ),
        ).fetchone()
    return row


def list_optimization_proposals(
    project_id: str, *, status: str | None = None, limit: int = 200
) -> list[dict[str, Any]]:
    query = "SELECT * FROM engineering_optimization_proposals WHERE project_id = %s"
    values: list[Any] = [project_id]
    if status:
        normalized = status.upper()
        if normalized not in PROPOSAL_STATUSES:
            raise EngineeringValidationError("Unbekannter Proposal-Status.")
        query += " AND status = %s"
        values.append(normalized)
    query += " ORDER BY priority DESC, created_at DESC LIMIT %s"
    values.append(min(max(int(limit), 1), 500))
    with get_connection() as connection:
        return connection.execute(query, values).fetchall()


def update_optimization_proposal(
    project_id: str, proposal_id: str, data: dict[str, Any]
) -> dict[str, Any]:
    status = str(data.get("status") or "").upper()
    if status not in PROPOSAL_STATUSES:
        raise EngineeringValidationError("Unbekannter Proposal-Status.")
    with get_connection() as connection:
        connection.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))',('engineering-project:'+project_id,))
        previous = connection.execute(
            'SELECT * FROM engineering_optimization_proposals WHERE proposal_id=%s AND project_id=%s FOR UPDATE',
            (proposal_id,project_id)).fetchone()
        if previous is None:
            raise NotFoundError(f'OptimizationProposal {proposal_id} nicht gefunden.')
        knowledge = previous['category'] == 'ENGINEERING_KNOWLEDGE'
        if knowledge:
            from backend.nis.engineering.knowledge import validate_knowledge_source
            from backend.nis.engineering.projects.project_context import current_project_id
            from backend.nis.infrastructure.persistence.db import ConcurrentUpdateError
            if project_id != current_project_id():
                raise EngineeringValidationError('Fremde Projektquelle ist nicht zulässig.')
            if data.get('confirmed_review') is not True or not str(data.get('actor') or '').strip() or not str(data.get('reason') or '').strip():
                raise EngineeringValidationError('Eine ausdrückliche Quellenprüfung mit Freigebendem und Begründung ist erforderlich.')
            validate_knowledge_source((previous['provenance'] or {}).get('knowledge_source') or {})
            source = (previous['provenance'] or {}).get('knowledge_source') or {}
            binding = (previous['provenance'] or {}).get('phase2_experience')
            if str(source.get('source_uri') or '').startswith('urn:nis:experience:'):
                from backend.nis.engineering.experience_binding import valid_experience_binding
                if status == 'ACCEPTED' and not valid_experience_binding(connection, project_id, binding, source):
                    raise EngineeringValidationError('Die gebundene Erfahrung ist veraltet oder nicht verfügbar.')
            elif binding is not None:
                raise EngineeringValidationError('Ungültige Erfahrungsbindung.')
            if previous['status']==status and previous['reviewed_by']==data['actor'] and previous['review_reason']==data['reason']:
                return previous
            from datetime import datetime
            try:
                expected_time=datetime.fromisoformat(str(data.get('expected_updated_at') or ''))
            except ValueError:
                expected_time=None
            if expected_time != previous['updated_at']:
                raise ConcurrentUpdateError('Die Wissensquelle wurde inzwischen geändert. Bitte neu prüfen.')
            if status=='ACCEPTED':
                source=previous['provenance']['knowledge_source']
                superseded=connection.execute("UPDATE engineering_optimization_proposals SET status='SUPERSEDED',updated_at=now() "
                    "WHERE project_id=%s AND category='ENGINEERING_KNOWLEDGE' AND status='ACCEPTED' AND proposal_id<>%s "
                    "AND provenance->'knowledge_source'->>'source_uri'=%s RETURNING proposal_id",
                    (project_id,proposal_id,source['source_uri'])).fetchall()
                from backend.nis.agent.tools.audit import record
                for old in superseded:
                    record(proposal_id,str(data['actor']),'KNOWLEDGE_SOURCE_SUPERSEDED','review_knowledge_source','SUPERSEDED',
                        {'old_proposal_id':str(old['proposal_id']),'new_proposal_id':proposal_id},connection=connection)
        row = connection.execute(
            """
            UPDATE engineering_optimization_proposals
            SET status = %s, reviewed_by = %s, review_reason = %s, updated_at = now()
            WHERE proposal_id = %s AND project_id = %s
            RETURNING *
            """,
            (status, data.get("actor"), data.get("reason"), proposal_id, project_id),
        ).fetchone()
        if knowledge:
            from backend.nis.agent.tools.audit import record
            record(proposal_id,str(data['actor']),'KNOWLEDGE_SOURCE_REVIEW',
                   'review_knowledge_source',status,{'proposal_id':proposal_id,
                       'before':previous['status'],'after':status,
                       'source_sha256':previous['provenance']['knowledge_source']['source_sha256']},connection=connection)
    if row is None:
        raise NotFoundError(f"OptimizationProposal {proposal_id} nicht gefunden.")
    return row
