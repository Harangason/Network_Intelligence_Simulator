"""Deterministic, advisory-only source-bound Results review calculations.

Persistence, scope authorization, audit and transaction boundaries are supplied
by the workflow service; this module never marks a technical gate as passed.
"""
from __future__ import annotations

from hashlib import sha256
import json
from typing import Any

VERSION = 1
GENERAL_QUESTIONS = (
    ("completeness", "Ist das Ergebnis hinsichtlich des beabsichtigten Umfangs vollständig?"),
    ("behavior", "Entspricht das beabsichtigte Verhalten den Anforderungen?"),
    ("constraints", "Sind die maßgeblichen Randbedingungen berücksichtigt?"),
    ("source", "Ist das Quellenverständnis fachlich zutreffend?"),
    ("plausibility", "Sind die Ergebnisse unter den bekannten Bedingungen plausibel?"),
)
ANSWERS = frozenset({"CONFIRMED", "INCORRECT", "REQUIREMENT_CHANGED", "UNKNOWN"})
REASONS = frozenset({"EXTERNAL_CHANGE", "CORRECTION", "ALTERNATIVE", "MISSING_INFORMATION", "UNDECIDED"})


def _hash(value: Any) -> str:
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def select_questions(*, project_id: str, source_versions: dict[str, Any], snapshot_id: str,
                     candidates: list[dict[str, Any]], seed: str) -> dict[str, Any]:
    if not project_id or not snapshot_id or not seed or not isinstance(source_versions, dict):
        raise ValueError("Projekt, Snapshot, Quellrevisionen und Seed sind erforderlich.")
    by_id: dict[str, dict[str, Any]] = {}
    for row in candidates:
        if not isinstance(row, dict) or not all(row.get(key) for key in ("object_type", "object_id", "label", "revision")):
            raise ValueError("Prüfpunkte benötigen Objekt, Name und Revision.")
        identity = f'{row["object_type"]}:{row["object_id"]}'
        if identity in by_id:
            raise ValueError("Doppelte Objektidentität im Prüfbestand.")
        by_id[identity] = dict(row)
    # Rank critical/uncertain rows first; a stable hash supplies the sampled
    # order of the remaining rows without depending on input ordering.
    def key(item: tuple[str, dict[str, Any]]) -> tuple[int, str]:
        identity, row = item
        risk = row.get("risk") if row.get("risk") in ("CRITICAL", "UNCERTAIN") else "NORMAL"
        return (0 if risk == "CRITICAL" else 1 if risk == "UNCERTAIN" else 2, _hash([seed, identity]))
    selected = sorted(by_id.items(), key=key)[:20]
    binding = {"project_id": project_id, "snapshot_id": snapshot_id, "source_versions": source_versions}
    questions = [{"id": "general:" + code, "label": label, "binding": binding} for code, label in GENERAL_QUESTIONS]
    for identity, row in selected:
        questions.append({"id": "object:" + _hash(identity), "label": row["label"], "object_type": row["object_type"],
                          "object_id": row["object_id"], "revision": row["revision"], "risk": row.get("risk", "NORMAL"),
                          "source_refs": row.get("source_refs") or [], "evidence_refs": row.get("evidence_refs") or [],
                          "binding": binding})
    return {"version": VERSION, "seed": seed, "candidate_digest": _hash(by_id), "binding": binding, "questions": questions}


def stale_questions(review: dict[str, Any], *, project_id: str, snapshot_id: str,
                    source_versions: dict[str, Any], object_revisions: dict[str, Any]) -> list[str]:
    binding = review.get("binding") or {}
    if binding.get("project_id") != project_id:
        raise ValueError("Die Prüfung gehört zu einem anderen Projekt.")
    baseline_stale = binding.get("snapshot_id") != snapshot_id or binding.get("source_versions") != source_versions
    return [q["id"] for q in review.get("questions", []) if
            (baseline_stale if q.get("object_id") is None else
             object_revisions.get(f'{q["object_type"]}:{q["object_id"]}') != q.get("revision"))]


def object_source_refs(row: dict[str, Any]) -> list[dict[str, Any]]:
    """Only extract source-bound facts from canonical saved object fields."""
    identity = row.get('identity') if isinstance(row.get('identity'), dict) else {}
    config = row.get('configuration') if isinstance(row.get('configuration'), dict) else {}
    candidates = list(identity.get('source_bindings') or [])
    if isinstance(config.get('reviewed_document_function'), dict):
        candidates.append(config['reviewed_document_function'])
    candidates.extend(config.get('reference_source_coverage') or [])
    refs = []
    for value in candidates:
        if not isinstance(value, dict):
            continue
        digest, fact_id = value.get('source_sha256'), value.get('fact_id')
        if not isinstance(digest, str) or len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest.lower()):
            continue
        ref = {'source_sha256': digest.lower(), 'fact_id': str(fact_id) if fact_id is not None else None,
               'source_quote': str(value.get('source_quote') or ''),
               'source_context': value.get('source_context') if isinstance(value.get('source_context'), list) else [],
               **({key:value[key] for key in ('source_start', 'source_end') if key in value})}
        if ref not in refs:
            refs.append(ref)
    return sorted(refs, key=_hash)


def reviewed_candidate(kind: str, row: dict[str, Any], analyses: list[dict[str, Any]]) -> dict[str, Any]:
    """Map only explicit object-bound findings; no name or text matching."""
    identifier = str(row['id'])
    refs = object_source_refs(row)
    evidence = []
    for analysis in analyses:
        for finding in analysis.get('findings') or []:
            if not isinstance(finding, dict):
                continue
            if str(finding.get('object_id') or '') != identifier or finding.get('object_type') != kind:
                continue
            evidence.append({'analysis_id': str(analysis['id']), 'analysis_type': analysis.get('analysis_type'),
                'analysis_status': analysis.get('status'), 'source_versions': analysis.get('source_versions') or {},
                'finding_sha256': _hash(finding), 'severity': str(finding.get('severity') or 'UNKNOWN'),
                'code': str(finding.get('code') or '')})
    evidence.sort(key=_hash)
    identity = row.get('identity') if isinstance(row.get('identity'), dict) else {}
    config = row.get('configuration') if isinstance(row.get('configuration'), dict) else {}
    stamps = [identity.get('reference_design'), config.get('reference_design')]
    unverified = any(isinstance(stamp, dict) and (stamp.get('qualification') == 'UNVERIFIED' or stamp.get('source') == 'REFERENCE_ASSUMPTION') for stamp in stamps)
    risk = 'CRITICAL' if any(e['severity'].upper() in {'ERROR', 'CRITICAL'} for e in evidence) else (
        'UNCERTAIN' if evidence or unverified or str(row.get('review_state') or '').lower() in {'unreviewed', 'pending'} else 'NORMAL')
    name = str(row.get('name') or row.get('display_name') or identifier)
    role = str(row.get('device_type') or '')
    if kind == 'HardwareNode' and role == 'SensorController':
        prompt = 'Sind Messgröße und vorgesehene Empfänger fachlich zutreffend?'
    elif kind == 'HardwareNode' and role == 'ActuatorController':
        prompt = 'Sind Stellbefehl und vorgesehene Rückmeldungen fachlich zutreffend?'
    else:
        prompt = {'HardwareNode':'Sind Rolle und Zuordnung fachlich zutreffend?',
                  'Function':'Sind Ausführung, Eingänge und Ausgänge fachlich zutreffend?',
                  'Interface':'Sind Transport und physischer Anschluss fachlich zutreffend?',
                  'Message':'Sind Bedeutung sowie Sender und Empfänger fachlich zutreffend?',
                  'Signal':'Sind Bedeutung, Einheit und Kodierung fachlich zutreffend?'}.get(kind, 'Ist dieser Prüfgegenstand fachlich zutreffend?')
    return {'object_type': kind, 'object_id': identifier, 'revision': row['version'],
        'label': name + ': ' + prompt, 'risk': risk,
        'source_refs': refs, 'evidence_refs': evidence}


def bind_source_locations(candidate: dict[str, Any], current_sources: dict[str, str] | None) -> dict[str, Any]:
    """Derive and persist a locator only for one exact, unambiguous quote."""
    result = {**candidate, 'source_refs': []}
    for value in candidate.get('source_refs') or []:
        ref = dict(value)
        text = (current_sources or {}).get(ref.get('source_sha256'))
        quote = ref.get('source_quote')
        if 'source_start' not in ref and 'source_end' not in ref and text is not None and isinstance(quote, str) and quote:
            start = text.find(quote)
            if start >= 0 and text.find(quote, start + 1) < 0:
                ref.update(source_start=start, source_end=start + len(quote))
        result['source_refs'].append(ref)
    return result


def source_state(question: dict[str, Any], current_sources: dict[str, str] | None) -> str:
    """Validate literal quote and locator in its current source; never guess."""
    refs = question.get('source_refs') or []
    if not refs or current_sources is None:
        return 'UNKNOWN'
    for ref in refs:
        if not isinstance(ref, dict) or not isinstance(ref.get('source_sha256'), str):
            return 'UNKNOWN'
        text = current_sources.get(ref['source_sha256'])
        if text is None:
            return 'STALE'
        quote = ref.get('source_quote')
        start, end = ref.get('source_start'), ref.get('source_end')
        if (not isinstance(quote, str) or not quote or type(start) is not int or type(end) is not int
                or not 0 <= start < end <= len(text) or text[start:end] != quote):
            return 'UNKNOWN'
    return 'CURRENT'
