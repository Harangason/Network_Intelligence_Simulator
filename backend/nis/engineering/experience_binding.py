"""Validate private Results experience against its live authoritative inputs.

This module operates on the caller's existing project transaction. A false
result means the derived source is not eligible for review or retrieval.
"""
from __future__ import annotations

from hashlib import sha256
import json
from typing import Any
from uuid import UUID
from backend.nis.engineering.projects.project_context import current_project_id

TABLES = {'HardwareNode':'engineering_hardware_nodes', 'Function':'engineering_functions',
          'Interface':'engineering_interfaces', 'Message':'engineering_messages', 'Signal':'engineering_signals'}


def digest(value: Any) -> str:
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def bound_analyses(connection, project: str, snapshot_id: str) -> list[dict[str, Any]]:
    rows = connection.execute("""
        SELECT a.id, a.analysis_type, a.status, a.source_versions, a.findings
        FROM engineering_analysis_snapshots a
        JOIN engineering_simulation_snapshots s ON s.project_id=a.project_id
        WHERE s.project_id=%s AND s.id=%s AND a.is_outdated=FALSE
          AND (a.id=s.validation_snapshot_id OR
               (a.analysis_type='results_analysis' AND a.input_data->>'simulation_snapshot_id'=s.id::text))
        ORDER BY a.created_at, a.id
    """, (project, snapshot_id)).fetchall()
    return [{**dict(row), 'id':str(row['id'])} for row in rows]


# Fixed engineering fields, never an arbitrary recursive rendering of snapshots.
_CHANGE_FIELDS = {
    'HardwareNode': [('device_type', 'Gerätetyp', ''), ('identity.installation_zone', 'Einbauort', '')],
    'Function': [('hardware_node_id', 'Zugeordnetes Gerät (Kennung)', '')],
    'Interface': [('hardware_node_id', 'Zugeordnetes Gerät (Kennung)', ''), ('function_id', 'Funktion (Kennung)', ''), ('interface_type', 'Technologie', '')],
    'Message': [('interface_id', 'Kommunikationsschnittstelle (Kennung)', ''), ('hardware_interface_id', 'Physischer Bus (Kennung)', ''), ('direction', 'Richtung', ''), ('cycle_ms', 'Zyklus', ' ms'), ('dlc', 'DLC', '')],
    'Signal': [('message_id', 'Nachricht (Kennung)', ''), ('start_bit', 'Start-Bit', ''), ('length_bits', 'Länge', ' Bit'), ('data_type', 'Datentyp', ''), ('factor', 'Faktor', ''), ('offset_value', 'Offset', ''), ('unit', 'Einheit', ''), ('min_value', 'Minimum', ''), ('max_value', 'Maximum', '')],
}
_MISSING = object()

def _change_field(snapshot: Any, path: str) -> Any:
    value = snapshot
    for part in path.split('.'):
        if not isinstance(value, dict) or part not in value:
            return _MISSING
        value = value[part]
    return value

def _change_value(value: Any, unit: str) -> str:
    if value is _MISSING:
        return 'nicht nachgewiesen'
    if value is None:
        return 'nicht festgelegt'
    if type(value) is bool:
        return 'ja' if value else 'nein'
    if type(value) in (str, int, float):
        if isinstance(value, float) and not __import__('math').isfinite(value):
            return 'nicht darstellbar'
        return str(value) + unit
    return 'nicht darstellbar'

def _change_descriptions(change: dict[str, Any]) -> list[str]:
    before, after = change.get('before'), change.get('after')
    if not isinstance(before, dict) or not isinstance(after, dict):
        return ['Fachliche Änderung: unbekannt (Objektversion nicht verfügbar).']
    fields = _CHANGE_FIELDS.get(change.get('object_type'), [])
    rows = []
    for path, label, unit in fields:
        left, right = _change_field(before, path), _change_field(after, path)
        if left is not _MISSING and right is not _MISSING and type(left) is type(right) and left == right:
            continue
        if left is _MISSING and right is _MISSING:
            continue
        rows.append(f'{label}: {_change_value(left, unit)} → {_change_value(right, unit)}')
    return (rows or ['Fachliche Änderung aus unterstützten Merkmalen nicht bestimmbar.']) + [
        'Weitere nicht aufgeführte Merkmale: unbekannt; Objektversionen fachlich prüfen.']


def render_experience_text(record: dict[str, Any], binding: dict[str, Any]) -> str:
    """Reconstruct all staged text solely from the stored bound decision."""
    qid, change_index = binding.get('question_id'), binding.get('change_index')
    if bool(qid) == (change_index is not None):
        raise ValueError('Ungültige Erfahrungsbindung.')
    if qid:
        question = next(q for q in record['questions'] if q['id'] == qid)
        answer = record['answers'][qid]
        parts = ['Fachliche Rückmeldung, noch nicht fachlich verallgemeinert.',
                 'Prüfpunkt: ' + question['label'], 'Antwort: ' + answer['answer'],
                 'Begründung: ' + answer.get('reason', ''),
                 'Objekt: ' + str(question.get('object_type') or 'Projekt') + ' ' + str(question.get('object_id') or binding['project_id']),
                 'Objektversion: ' + str(question.get('revision') or 'nicht angegeben')]
        for ref in question.get('source_refs', []):
            parts.extend(['Quellenhash: ' + ref['source_sha256'], 'Fundstelle: ' + ref.get('source_quote', '')])
        parts.extend('Quellenhash: ' + value for value in question.get('source_digests') or [])
    else:
        change = record['changes'][change_index]
        parts = ['Fachlicher Änderungsanlass; die Klassifikation ist eine Nutzerangabe, kein bewiesener Fehler.',
                 'Objekt: ' + change['object_type'] + ' ' + change['object_id'],
                 'Anlass: ' + change['reason'], 'Hinweis: ' + change.get('note', ''),
                 'Vorher: ' + str(change['before'].get('name') or '') + ' (Version ' + str(change['before_version']) + ')',
                 'Nachher: ' + str(change['after'].get('name') or '') + ' (Version ' + str(change['after_version']) + ')']
        parts.extend(_change_descriptions(change))
        for ref in change.get('source_refs', []):
            parts.extend(['Quellenhash: ' + ref['source_sha256'], 'Fundstelle: ' + ref.get('source_quote', '')])
    parts.extend(['Simulationssnapshot: ' + binding['snapshot_id'], 'Prüfrevision: ' + str(binding['review_revision']),
                  'Unsicherheit: Ein Review ist weder technische Validierung noch Freigabe.'])
    return '\n'.join(parts)


def valid_experience_binding(connection, project: str, binding: Any, source: Any) -> bool:
    if current_project_id() != project or not isinstance(binding, dict) or binding.get('project_id') != project or binding.get('version') != 1:
        return False
    try:
        UUID(str(binding.get('snapshot_id') or ''))
    except (ValueError, TypeError, AttributeError):
        return False
    row = connection.execute('SELECT context,versions FROM engineering_workflow_projects WHERE project_id=%s', (project,)).fetchone()
    if not row:
        return False
    record = (row.get('context') or {}).get('results_human_review_v1')
    if not isinstance(record, dict) or (record.get('binding') or {}).get('snapshot_id') != binding.get('snapshot_id'):
        return False
    try:
        expected = render_experience_text(record, binding)
    except (KeyError, TypeError, IndexError, StopIteration, ValueError):
        return False
    if not isinstance(source, dict) or source.get('text') != expected or source.get('source_sha256') != sha256(expected.encode('utf-8')).hexdigest():
        return False
    snap = connection.execute('SELECT status,job_id,is_outdated,source_versions FROM engineering_simulation_snapshots WHERE project_id=%s AND id=%s', (project, binding['snapshot_id'])).fetchone()
    snapshot_version = (snap.get('source_versions') or {}).get('simulation') if snap else None
    active_version = (row.get('versions') or {}).get('simulation')
    if (not snap or snap.get('status') != 'COMPLETED' or not snap.get('job_id') or snap.get('is_outdated')
            or type(snapshot_version) is not int or type(active_version) is not int or snapshot_version != active_version):
        return False
    conversation = connection.execute("SELECT state->'engineering_draft' AS draft FROM engineering_agent_conversations WHERE project_id=%s", (project,)).fetchone()
    draft = (conversation or {}).get('draft')
    if not isinstance(draft, dict) or draft.get('project_id') != project or not isinstance(draft.get('sources'), list) or not draft['sources']:
        return False
    current_sources = {}
    for source in draft['sources']:
        if not isinstance(source, dict) or not isinstance(source.get('text'), str):
            return False
        value = sha256(source['text'].encode('utf-8')).hexdigest()
        if source.get('source_sha256') and source['source_sha256'] != value:
            return False
        current_sources[value] = source['text']
    analyses = bound_analyses(connection, project, binding['snapshot_id'])
    qid, change_index = binding.get('question_id'), binding.get('change_index')
    if bool(qid) == (change_index is not None):
        return False
    if qid:
        question = next((q for q in record.get('questions', []) if isinstance(q, dict) and q.get('id') == qid), None)
        answer = (record.get('answers') or {}).get(qid)
        if not question or not answer or answer.get('answer') == 'UNKNOWN' or digest(question) != binding.get('item_sha256') or digest(answer) != binding.get('decision_sha256'):
            return False
        if question.get('object_id'):
            entry = question
        else:
            expected = question.get('source_digests')
            return expected is not None and sorted(current_sources) == expected and question.get('analysis_digest') == digest(analyses)
    else:
        changes = record.get('changes') or []
        if type(change_index) is not int or change_index < 0 or change_index >= len(changes):
            return False
        entry = changes[change_index]
        if not isinstance(entry, dict) or entry.get('reason') == 'UNDECIDED' or digest(entry) != binding.get('item_sha256'):
            return False
    kind = entry.get('object_type'); table = TABLES.get(kind)
    if not table or not entry.get('object_id'):
        return False
    try:
        UUID(str(entry['object_id']))
    except (ValueError, TypeError, AttributeError):
        return False
    obj = connection.execute(f'SELECT version FROM {table} WHERE project_id=%s AND id=%s', (project, entry['object_id'])).fetchone()
    version = entry.get('revision') if qid else entry.get('after_version')
    if not obj or obj.get('version') != version:
        return False
    from backend.nis.workflow.services.results_review import source_state
    if source_state(entry, current_sources) != 'CURRENT':
        return False
    from backend.nis.workflow.services.results_review import reviewed_candidate
    current_evidence = reviewed_candidate(kind, {'id':entry['object_id'], 'version':version}, analyses)['evidence_refs']
    if current_evidence != (entry.get('evidence_refs') or []):
        return False
    return True
