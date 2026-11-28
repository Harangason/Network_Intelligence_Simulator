"""Real project-bound intake persistence; run only through the isolated SQL launcher."""
from copy import deepcopy
from uuid import uuid4

from backend.nis.agent.api.tool_contract import Permission
from backend.nis.agent.tools import wizard_intake
from backend.nis.agent.tools.runtime import ToolAuthority, execute


def _legacy_state():
    # Same valid full-mode draft shape as test_wizard_intake.full_state.
    binding = {'source': 'Originalquelle', 'values': {}}
    return {
        'taskText': 'Zwei Sensoren, ein Controller und zwei Aktoren.',
        'notes': 'Originale Projektangabe', 'taskFiles': [], 'step': 3,
        'selectedIndustry': 'custom', 'selectedTechnologies': ['I2C'],
        'networkArchitecture': 'sensor_ecu_actuator', 'manualTechnologyScope': 'full:custom',
        'manualNetworkArchitecture': True, 'acceptedDomainMismatch': '',
        'equipmentEdits': deepcopy(binding), 'communicationSystemEdits': deepcopy(binding),
        'equipmentClusterEdits': deepcopy(binding), 'documentAnswers': deepcopy(binding),
        'documentFunctions': deepcopy(binding), 'documentRoles': deepcopy(binding),
        'documentIntake': None, 'reviewedDocument': None, 'referenceDesign': None,
        'documentMinimum': False, 'referenceExample': False, 'referenceClarification': '',
        'scope': ['engineering_model', 'simulation'], 'process': ['review_gate'],
    }


def _save(authority, state, revision=0, operation=None):
    return execute(authority, 'save_wizard_intake', Permission.GENERATE_PROPOSAL,
                   {'mode': 'full', 'revision': revision,
                    'operation_id': operation or uuid4().hex, 'state': state}, wizard_intake.save)


def _inspect(authority):
    result = execute(authority, 'read_wizard_intake', Permission.READ_MODEL,
                     {'mode': 'full'}, wizard_intake.inspect)
    assert result.success, result.findings
    return result.data


def test_valid_legacy_intake_without_document_technology_answers_round_trips():
    authority = ToolAuthority('intake-legacy-technology-' + uuid4().hex)
    state = _legacy_state()
    assert 'documentTechnologyAnswers' not in state
    saved = _save(authority, state)
    assert saved.success, saved.findings
    restored = _inspect(authority)
    assert restored == saved.data
    assert restored['state'] == state
    assert 'documentTechnologyAnswers' not in restored['state']
    assert restored['revision'] == 1
    assert restored['project_id'] == authority.project_id
    assert restored['mode'] == 'full'


def test_document_technology_answers_round_trip_with_revision_and_project_controls():
    authority = ToolAuthority('intake-technology-' + uuid4().hex)
    state = _legacy_state()
    state['documentTechnologyAnswers'] = {
        'source': 'reviewed-source-sha256', 'project': authority.project_id, 'mode': 'full',
        'values': {
            'technology-total': {
                'selected_evidence_id': 'evidence-total',
                'scope_confirmation': 'SAME_PROJECT_TOTAL',
                'quantity_meaning_confirmation': 'NETWORK_COUNT',
            },
            'technology-specific': {'selected_evidence_id': 'evidence-specific'},
            'technology-unresolved': {'selected_evidence_id': ''},
        },
    }
    operation = uuid4().hex
    saved = _save(authority, state, operation=operation)
    # On the unchanged product this is the real STATE_FIELDS whitelist failure.
    assert saved.success, saved.findings
    restored = _inspect(authority)
    assert restored == saved.data
    assert restored['state'] == state
    assert restored['revision'] == 1
    assert restored['project_id'] == authority.project_id
    assert restored['mode'] == 'full'
    repeated = _save(authority, state, operation=operation)
    assert repeated.success, repeated.findings
    assert repeated.data == saved.data
    other = ToolAuthority('intake-technology-other-' + uuid4().hex)
    assert _inspect(other) is None

    revised = deepcopy(state)
    revised['documentTechnologyAnswers']['values']['technology-unresolved'] = {
        'selected_evidence_id': 'evidence-later',
    }
    stale = _save(authority, revised, revision=0)
    assert not stale.success and stale.status.value == 'CONFLICT'
    assert _inspect(authority) == restored
    updated = _save(authority, revised, revision=1)
    assert updated.success, updated.findings
    assert updated.data['revision'] == 2
    assert _inspect(authority) == updated.data
    assert updated.data['state'] == revised


def test_document_technology_answers_preserve_full_original_source_longer_than_256_characters():
    import json

    authority = ToolAuthority('intake-technology-full-source-' + uuid4().hex)
    # Plain original document, no analysis envelope or generated review marker.
    # With no attachments, documentRequestSource appends exactly one newline.
    source = (
        '# Originalauftrag: Temperaturregelung im Labor\n'
        'Zwei Temperatursensoren liefern getrennte Messwerte an einen Controller.\n'
        'Der Controller steuert zwei Ventilaktoren und protokolliert die jeweiligen Stellbefehle.\n'
        'Die Quelle unterscheidet den Umfang der Teilnehmer von der Anzahl der Kommunikationsnetze.\n'
        '## Kommunikationssysteme\n'
        'Die Sensoranschluesse verwenden I2C; die Aktoren bleiben ausdruecklich benannte lokale Ausgaenge.\n'
        'Eine zweite Quellenstelle nennt I2C erneut und bleibt als eigene belegte Fundstelle erhalten.\n'
        '## Projektgrenzen\n'
        'Offene Anschlussangaben sind durch die normale Pruefung zu klaeren. Es werden keine Teilnehmer,\n'
        'Netzwerke oder Freigaben aus der blossen Wiederholung eines Technologienamens erzeugt.\n'
        'Dieser gesamte Originaltext muss beim Speichern und Wiederaufnehmen unveraendert bleiben.\n'
    )
    assert len(source) > 256
    state = _legacy_state()
    state['taskText'] = source
    state['documentTechnologyAnswers'] = {
        'source': source, 'project': authority.project_id, 'mode': 'full',
        'values': {'technology-source': {'selected_evidence_id': 'source-evidence'}},
    }
    encoded = json.dumps(state, ensure_ascii=False, sort_keys=True,
                         separators=(',', ':'), allow_nan=False).encode('utf-8')
    # A long original is valid within the existing whole-draft limit, not a new cap.
    assert len(encoded) <= wizard_intake.MAX_INTAKE_BYTES
    saved = _save(authority, state)
    assert saved.success, saved.findings
    restored = _inspect(authority)
    assert restored == saved.data
    assert restored['state'] == state
    assert restored['state']['taskText'] == source
    assert restored['state']['documentTechnologyAnswers']['source'] == source
    assert restored['revision'] == 1
    assert restored['project_id'] == authority.project_id
    assert restored['mode'] == 'full'
