"""Project-scoped Results review using the existing workflow transaction.

This records human evidence only. It never mutates workflow technical statuses,
engineering objects, or any release/validation/approval decision.
"""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
from typing import Any
from uuid import UUID

from psycopg.types.json import Jsonb
from backend.nis.engineering.pagination import all_pages
from backend.nis.engineering.projects.project_context import current_project_id, normalize_context_project_id
from backend.nis.infrastructure.persistence.db import get_connection, mark_project_files_changed
from backend.nis.infrastructure.persistence.repository import list_objects, list_versions
from backend.nis.workflow.services.results_review import ANSWERS, REASONS, select_questions, reviewed_candidate, source_state, bind_source_locations
from backend.nis.workflow.services.service import WorkflowConflictError, WorkflowStatusService

KEY = 'results_human_review_v1'
OBJECT_TYPES = ('HardwareNode', 'Function', 'Interface', 'Message', 'Signal')
MAX_OPERATIONS = 1000


def _hash(value: Any) -> str:
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def _time() -> str:
    return datetime.now(timezone.utc).isoformat()


class ResultsReviewService:
    def __init__(self, project_id: str):
        self.project_id = normalize_context_project_id(project_id)
        self._scope()

    def _scope(self):
        if current_project_id() != self.project_id:
            raise WorkflowConflictError('Projektkontext der Prüfung hat sich geändert.')

    def _sources(self):
        """Only current project draft texts with recomputable raw source hashes."""
        self._scope()
        with get_connection() as connection:
            row = connection.execute("SELECT state->'engineering_draft' AS draft FROM engineering_agent_conversations WHERE project_id=%s", (self.project_id,)).fetchone()
        draft = (row or {}).get('draft')
        if not isinstance(draft, dict) or draft.get('project_id') != self.project_id or not isinstance(draft.get('sources'), list):
            return None
        digests = {}
        for source in draft['sources']:
            if not isinstance(source, dict) or not isinstance(source.get('text'), str):
                return None
            digest = sha256(source['text'].encode('utf-8')).hexdigest()
            if source.get('source_sha256') and source['source_sha256'] != digest:
                return None
            digests[digest] = source['text']
        return digests or None

    def _analyses(self, snapshot_id):
        self._scope()
        from backend.nis.engineering.experience_binding import bound_analyses
        with get_connection() as connection:
            return bound_analyses(connection, self.project_id, snapshot_id)

    def _objects(self, analyses=None):
        self._scope()
        rows = []
        sources = self._sources()
        for kind in OBJECT_TYPES:
            for row in all_pages(list_objects, kind):
                if row.get('id') is not None and row.get('version') is not None:
                    rows.append(bind_source_locations(reviewed_candidate(kind, row, analyses or []), sources))
        return rows

    def _question_state(self, question, candidates, current_sources, snapshot, analyses):
        if (not snapshot or snapshot.get('project_id') != self.project_id or snapshot.get('is_outdated')
                or snapshot.get('status') != 'COMPLETED' or not snapshot.get('job_id')):
            return 'STALE'
        if not question.get('object_id'):
            expected = question.get('source_digests')
            if expected is None or current_sources is None:
                return 'UNKNOWN'
            return 'CURRENT' if sorted(current_sources) == expected and question.get('analysis_digest') == _hash(analyses) else 'STALE'
        current = next((r for r in candidates if r['object_type'] == question['object_type'] and r['object_id'] == question['object_id']), None)
        if current is None or current['revision'] != question.get('revision'):
            return 'STALE'
        if current['source_refs'] != question.get('source_refs', []) or current['evidence_refs'] != question.get('evidence_refs', []):
            return 'STALE'
        return source_state(question, current_sources)

    def _snapshot(self, workflow, snapshot_id):
        self._scope()
        row = workflow.get_simulation_snapshot(snapshot_id, require_current=True, metadata_only=True)
        if not row or row.get('is_outdated') or not row.get('job_id') or row.get('status') != 'COMPLETED':
            raise WorkflowConflictError('Ein aktueller, zugeordneter Simulationssnapshot ist erforderlich.')
        return row

    def read(self):
        self._scope()
        state = WorkflowStatusService(self.project_id).get()
        self._scope()
        review = (state.get('context') or {}).get(KEY)
        if not review:
            return None
        result = json.loads(json.dumps(review))
        snapshot = WorkflowStatusService(self.project_id).get_simulation_snapshot(result['binding']['snapshot_id'], require_current=True, metadata_only=True)
        analyses = self._analyses(result['binding']['snapshot_id'])
        candidates = self._objects(analyses)
        sources = self._sources()
        for question in result['questions']:
            question['freshness'] = self._question_state(question, candidates, sources, snapshot, analyses)
            question['is_outdated'] = question['freshness'] == 'STALE'
        return result

    def apply(self, *, operation: str, payload: dict[str, Any], expected_revision: int,
              retry_key: str, actor: str):
        self._scope()
        if not isinstance(payload, dict) or type(expected_revision) is not int or expected_revision < 0:
            raise ValueError('Ungültige Prüfungsversion oder Eingabe.')
        if not isinstance(retry_key, str) or not retry_key.strip() or len(retry_key) > 160:
            raise ValueError('Ein begrenzter Wiederholungsschlüssel ist erforderlich.')
        if not isinstance(actor, str) or not actor.strip() or len(actor) > 160:
            raise ValueError('Akteur ist erforderlich.')
        request_hash = _hash({'operation': operation, 'payload': payload, 'expected_revision': expected_revision, 'actor': actor})
        with get_connection() as connection:
            self._scope()
            connection.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", ('engineering-project:' + self.project_id,))
            workflow = WorkflowStatusService(self.project_id)
            self._scope()
            state = workflow._get_locked(connection)
            self._scope()
            raw = connection.execute('SELECT context FROM engineering_workflow_projects WHERE project_id=%s', (self.project_id,)).fetchone()
            context = dict((raw or {}).get('context') or {})
            record = context.get(KEY)
            if record and retry_key in record.get('operations', {}):
                receipt = record['operations'][retry_key]
                if receipt['request_sha256'] != request_hash:
                    raise WorkflowConflictError('Wiederholungsschlüssel mit anderer Eingabe verwendet.')
                return receipt['result']
            actual = int(record.get('revision', 0)) if record else 0
            if expected_revision != actual:
                raise WorkflowConflictError('Die Prüfung wurde inzwischen geändert.')
            if record and len(record.get('operations', {})) >= MAX_OPERATIONS:
                raise WorkflowConflictError('Prüfhistorie voll; Archivierung erforderlich.')
            if operation == 'create':
                snapshot_id = str(payload.get('snapshot_id') or '')
                try:
                    UUID(snapshot_id)
                except ValueError as error:
                    raise ValueError('Ungültiger Simulationssnapshot.') from error
                snapshot = self._snapshot(workflow, snapshot_id)
                seed = _hash([self.project_id, snapshot_id, snapshot.get('source_versions'), 'results-review-v1'])
                sources = self._sources()
                analyses = self._analyses(snapshot_id)
                generated = select_questions(project_id=self.project_id, snapshot_id=snapshot_id,
                    source_versions=snapshot.get('source_versions') or {}, candidates=self._objects(analyses), seed=seed)
                for question in generated['questions']:
                    if not question.get('object_id'):
                        question['source_digests'] = sorted(sources) if sources is not None else None
                        question['analysis_digest'] = _hash(analyses)
                # Preserve old decisions, rather than silently deleting history.
                previous = list((record or {}).get('history') or [])
                if record:
                    old = {k: v for k, v in record.items() if k not in ('history', 'operations')}
                    previous.append(old)
                if len(previous) > 50:
                    raise WorkflowConflictError('Prüfhistorie voll; Archivierung erforderlich.')
                operations = dict((record or {}).get('operations') or {})
                record = {**generated, 'revision': actual, 'answers': {}, 'changes': list((record or {}).get('changes') or []), 'history': previous, 'operations': operations}
            elif not record:
                raise WorkflowConflictError('Es existiert noch keine Abschlussprüfung.')
            elif operation == 'answer':
                qid, value = payload.get('question_id'), payload.get('answer')
                question = next((q for q in record['questions'] if q['id'] == qid), None)
                if question is None or value not in ANSWERS:
                    raise ValueError('Unbekannte Frage oder Antwort.')
                snapshot = workflow.get_simulation_snapshot(record['binding']['snapshot_id'], require_current=True, metadata_only=True)
                analyses = self._analyses(record['binding']['snapshot_id'])
                freshness = self._question_state(question, self._objects(analyses), self._sources(), snapshot, analyses)
                if freshness != 'CURRENT' and value != 'UNKNOWN':
                    raise WorkflowConflictError('Quellen- oder Objektbindung ist nicht aktuell nachgewiesen.')
                reason = str(payload.get('reason') or '')
                if len(reason) > 4000:
                    raise ValueError('Begründung ist zu lang.')
                record['answers'][qid] = {'answer': value, 'reason': reason, 'actor': actor, 'at': _time(),
                                          'question_revision': question.get('revision')}
            elif operation == 'change':
                kind, identifier, before_version, after_version = (payload.get(k) for k in ('object_type','object_id','before_version','after_version'))
                reason = payload.get('reason')
                if kind not in OBJECT_TYPES or not identifier or reason not in REASONS or type(before_version) is not int or type(after_version) is not int or before_version >= after_version:
                    raise ValueError('Änderung benötigt Objekt, Versionen und einen gültigen Anlass.')
                versions = {row['version']: row for row in list_versions(kind, str(identifier))}
                before, after = versions.get(before_version), versions.get(after_version)
                if not before or not after:
                    raise WorkflowConflictError('Gebundene Objektversionen fehlen im aktuellen Projekt.')
                current = {(r['object_type'], r['object_id']): r for r in self._objects(self._analyses(record['binding']['snapshot_id']))}
                candidate = current.get((kind, str(identifier)))
                if not candidate or candidate['revision'] != after_version:
                    raise WorkflowConflictError('Die Nachher-Version ist nicht aktuell.')
                note = str(payload.get('note') or '')
                if len(note) > 4000:
                    raise ValueError('Begründung ist zu lang.')
                record['changes'].append({'object_type': kind, 'object_id': str(identifier), 'before_version': before_version,
                    'after_version': after_version, 'before': before['snapshot'], 'after': after['snapshot'],
                    'reason': reason, 'note': note, 'actor': actor, 'at': _time(), 'source_versions': state['versions'],
                    'source_refs': candidate['source_refs'], 'evidence_refs': candidate['evidence_refs']})
            elif operation == 'experience':
                # Only already-saved, source-current human decisions may enter
                # the existing private source proposal/review path.
                qid, change_index = payload.get('question_id'), payload.get('change_index')
                if bool(qid) == (change_index is not None):
                    raise ValueError('Genau eine gespeicherte Antwort oder Änderung auswählen.')
                snapshot = workflow.get_simulation_snapshot(record['binding']['snapshot_id'], require_current=True, metadata_only=True)
                analyses = self._analyses(record['binding']['snapshot_id'])
                candidates = self._objects(analyses)
                sources = self._sources()
                if qid:
                    question = next((q for q in record['questions'] if q['id'] == qid), None)
                    answer = record['answers'].get(qid)
                    if not question or not answer or answer.get('answer') == 'UNKNOWN':
                        raise WorkflowConflictError('Es fehlt eine beurteilte gespeicherte Antwort.')
                    if self._question_state(question, candidates, sources, snapshot, analyses) != 'CURRENT':
                        raise WorkflowConflictError('Die gebundene Quellen- oder Objektversion ist nicht aktuell.')
                else:
                    if type(change_index) is not int or change_index < 0 or change_index >= len(record['changes']):
                        raise ValueError('Änderung nicht gefunden.')
                    change = record['changes'][change_index]
                    current = next((r for r in candidates if r['object_type'] == change['object_type'] and r['object_id'] == change['object_id']), None)
                    if (not current or current['revision'] != change['after_version'] or current['source_refs'] != change.get('source_refs')
                            or source_state(change, sources) != 'CURRENT'):
                        raise WorkflowConflictError('Für die Änderung fehlt eine aktuelle Objekt- und Quellenbindung.')
                    if change['reason'] == 'UNDECIDED':
                        raise WorkflowConflictError('Der Änderungsanlass ist noch offen.')
                if not snapshot or snapshot.get('is_outdated'):
                    raise WorkflowConflictError('Die gebundene Simulation ist nicht aktuell.')
                from backend.nis.engineering.knowledge import CanonicalKnowledgeService
                from backend.nis.engineering.experience_binding import render_experience_text
                experience_binding = {'version': 1, 'project_id': self.project_id,
                    'snapshot_id': record['binding']['snapshot_id'], 'question_id': qid, 'change_index': change_index,
                    'item_sha256': _hash(question if qid else change), 'review_revision': actual,
                    'decision_sha256': _hash(answer) if qid else None}
                text = render_experience_text(record, experience_binding)
                proposal = CanonicalKnowledgeService().stage_source({'project_id':self.project_id,
                    'name':'Fachliche Projekterfahrung', 'text':text, 'revision':str(actual),
                    'source_uri':'urn:nis:experience:' + _hash([self.project_id, record['binding']['snapshot_id'], qid, change_index]),
                    'scope':'project_private'}, experience_binding=experience_binding, connection=connection)
                record.setdefault('experience_candidates', []).append({'proposal_id': str(proposal['proposal_id']),
                    'question_id': qid, 'change_index': change_index, 'review_revision': actual,
                    'status': str(proposal.get('status') or 'PROPOSED')})
            elif operation == 'reclassify':
                index, reason = payload.get('change_index'), payload.get('reason')
                if type(index) is not int or index < 0 or index >= len(record['changes']) or reason not in REASONS:
                    raise ValueError('Ungültiger Änderungsanlass.')
                change = record['changes'][index]
                history = change.setdefault('reason_history', [])
                history.append({'reason': change['reason'], 'actor': change['actor'], 'at': change['at']})
                change.update({'reason': reason, 'actor': actor, 'at': _time()})
            else:
                raise ValueError('Unbekannte Prüfaktion.')
            record['revision'] = actual + 1
            result = {'project_id': self.project_id, 'revision': record['revision'], 'operation': operation}
            record['operations'][retry_key] = {'request_sha256': request_hash, 'result': result}
            context[KEY] = record
            connection.execute('UPDATE engineering_workflow_projects SET context=%s, updated_at=now() WHERE project_id=%s',
                               (Jsonb(context), self.project_id))
            connection.execute("INSERT INTO engineering_workflow_events (project_id, step, event_type, reason, source_versions, actor) VALUES (%s, 'results_analysis', 'REVIEW_EVIDENCE', %s, %s, %s)",
                               (self.project_id, operation, Jsonb(state['versions']), actor))
            mark_project_files_changed()
            return result
