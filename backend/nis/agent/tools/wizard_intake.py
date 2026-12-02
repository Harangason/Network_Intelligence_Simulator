"""Editable wizard input in the existing project conversation, never run authority."""
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json

from pydantic import BaseModel, ConfigDict, Field

from backend.nis.agent.tools import conversation
from backend.nis.engineering.projects.project_context import current_project_id
from backend.nis.infrastructure.persistence.db import ConcurrentUpdateError, get_connection
from backend.nis.workflow.services.service import WorkflowStatusService


# The same UI state formerly lived only in IndexedDB. No execution/approval keys.
STATE_FIELDS = {
    'taskText', 'notes', 'taskFiles', 'step', 'selectedIndustry', 'selectedTechnologies',
    'networkArchitecture', 'manualTechnologyScope', 'manualNetworkArchitecture',
    'acceptedDomainMismatch', 'equipmentEdits', 'communicationSystemEdits',
    'equipmentClusterEdits', 'documentIntake', 'reviewedDocument', 'documentAnswers',
    'documentTechnologyAnswers',
    'documentFunctions', 'documentRoles', 'documentMinimum', 'referenceExample',
    'referenceClarification', 'referenceDesign', 'architectureAiProposal', 'parameterMode',
    'customParameters', 'documentIntakeError', 'referenceError', 'referenceSignature',
    'referenceOriginDraft',
    'scope', 'process',
    'projectName', 'projectNameBaseline', 'linkedDraftId',
}
MAX_INTAKE_BYTES = 32 * 1024 * 1024


class IntakeCommand(BaseModel):
    model_config = ConfigDict(extra='forbid')
    mode: str = Field(pattern='^(full|can)$')
    operation_id: str = Field(min_length=8, max_length=120)
    revision: int = Field(ge=0, strict=True)
    state: dict
    request_revision: str | None = Field(default=None, max_length=160)


def inspect(arguments=None):
    """Read committed input only; never reconcile/start a model or worker."""
    mode = (arguments or {}).get('mode')
    if mode not in (None, 'full', 'can'):
        raise ValueError('Unbekannter Wizardmodus.')
    with get_connection() as conn:
        row = conn.execute(
            "SELECT state->'wizard_intake' AS draft FROM engineering_agent_conversations WHERE project_id=%s",
            (current_project_id(),),
        ).fetchone()
    draft = row['draft'] if row else None
    if draft and draft.get('project_id') != current_project_id():
        raise ConcurrentUpdateError('Der gespeicherte Entwurf gehört nicht zu diesem Projekt.')
    if draft and mode and draft['mode'] != mode:
        raise ConcurrentUpdateError('Der gespeicherte Entwurf gehört zu einem anderen Wizardmodus. Projekt erneut öffnen.')
    return deepcopy(draft)


def _validate_reference_origin_draft(value):
    """Validate editable UI state only; it is never a review or approval."""
    from backend.nis.agent.orchestration.project_intake import document_response_json
    from backend.nis.engineering.projects.project_context import normalize_context_project_id

    if (not isinstance(value, dict) or set(value) - {'binding', 'choices', 'invalid'}
            or not isinstance(value.get('binding'), str)
            or not isinstance(value.get('choices'), dict)
            or ('invalid' in value and type(value['invalid']) is not bool)):
        raise ValueError('Ungültiger Entwurf der Datenherkunft.')
    choices, binding = value['choices'], value['binding']
    if value.get('invalid') and (binding or choices):
        raise ValueError('Beschädigte Herkunftsentscheidungen müssen vor der Auswahl erneut geprüft werden.')
    for identity, choice in choices.items():
        if (not isinstance(identity, str) or not identity
                or not isinstance(choice, dict)
                or set(choice) != {'action', 'sourceText', 'sourceName'}
                or choice.get('action') not in ('', 'PRIMARY_MEASUREMENT', 'CONFIRM_ADDITIONAL', 'DISCARD')
                or not isinstance(choice.get('sourceText'), str)
                or not isinstance(choice.get('sourceName'), str)):
            raise ValueError('Ungültige bearbeitbare Herkunftsentscheidung.')
    if not binding:
        if choices:
            raise ValueError('Herkunftsentscheidungen benötigen eine Projekt- und Quellenbindung.')
        return
    try:
        bound = document_response_json(binding)
    except (ValueError, TypeError) as error:
        raise ValueError('Ungültige Bindung der Herkunftsentscheidungen.') from error
    if (not isinstance(bound, list) or len(bound) != 6 or not isinstance(bound[0], str)
            or not bound[0].strip() or normalize_context_project_id(bound[0]) != current_project_id()
            or not isinstance(bound[1], str) or not bound[1]
            or type(bound[2]) is not int or bound[2] < 1
            or any(not isinstance(item, str) or len(item) != 64
                   or any(ch not in '0123456789abcdef' for ch in item) for item in bound[3:5])
            or not isinstance(bound[5], dict) or not isinstance(bound[5].get('communication'), list)):
        raise ValueError('Herkunftsentscheidungen besitzen keine gültige Projekt- und Quellenbindung.')
    identities = [row.get('id') for row in bound[5]['communication'] if isinstance(row, dict)]
    if (len(identities) != len(bound[5]['communication']) or any(not isinstance(key, str) or not key for key in identities)
            or len(set(identities)) != len(identities) or not set(choices) <= set(identities)):
        raise ValueError('Herkunftsentscheidungen müssen zu den gebundenen Nachrichten gehören.')



def save(arguments):
    command = IntakeCommand.model_validate({key: value for key, value in arguments.items() if not key.startswith('_')})
    value = deepcopy(command.state)
    if set(value) - STATE_FIELDS:
        raise ValueError('Der Entwurf enthält unbekannte oder serverseitig verwaltete Felder.')
    if not isinstance(value.get('taskText'), str) or not isinstance(value.get('taskFiles'), list):
        raise ValueError('Beschreibung und Quellenliste fehlen im Wizardentwurf.')
    if type(value.get('step')) is not int or not 0 <= value['step'] <= (5 if command.mode == 'can' else 4):
        raise ValueError('Der gespeicherte Wizardschritt ist ungültig.')
    initial = set(value) == {'taskText', 'taskFiles', 'step'}
    if initial and value != {'taskText': '', 'taskFiles': [], 'step': 0}:
        raise ValueError('Ein leerer Anfangsentwurf muss am ersten Schritt beginnen.')
    if 'referenceOriginDraft' in value:
        _validate_reference_origin_draft(value['referenceOriginDraft'])
    if not initial:
        for key in ('projectName', 'projectNameBaseline', 'linkedDraftId'):
            if key in value and (not isinstance(value[key], str) or len(value[key]) > 160):
                raise ValueError(f'Ungültige Projektbindung: {key}.')
        for key in ('notes', 'selectedIndustry', 'networkArchitecture', 'manualTechnologyScope',
                    'acceptedDomainMismatch', 'referenceClarification'):
            if not isinstance(value.get(key), str):
                raise ValueError(f'Ungültiges Textfeld im Wizardentwurf: {key}.')
        for key in ('manualNetworkArchitecture', 'documentMinimum', 'referenceExample'):
            if type(value.get(key)) is not bool:
                raise ValueError(f'Ungültiges Auswahlfeld im Wizardentwurf: {key}.')
        for key in ('selectedTechnologies', 'scope', 'process'):
            if key not in value and key != 'selectedTechnologies':
                continue  # Older local drafts did not persist scope/process.
            if not isinstance(value.get(key), list) or any(not isinstance(item, str) for item in value[key]):
                raise ValueError(f'Ungültige Auswahl im Wizardentwurf: {key}.')
        for key in ('equipmentEdits', 'communicationSystemEdits', 'equipmentClusterEdits',
                    'documentAnswers', 'documentFunctions', 'documentRoles'):
            item = value.get(key)
            if not isinstance(item, dict) or not isinstance(item.get('source'), str) or not isinstance(item.get('values'), dict):
                raise ValueError(f'Ungültige Feldbindung im Wizardentwurf: {key}.')
        for key in ('documentIntake', 'reviewedDocument', 'referenceDesign'):
            if value.get(key) is not None and not isinstance(value[key], dict):
                raise ValueError(f'Ungültiger Quellenbefund im Wizardentwurf: {key}.')
        technology_answers = value.get('documentTechnologyAnswers')
        if technology_answers is not None:
            if (not isinstance(technology_answers, dict)
                    or set(technology_answers) != {'source', 'project', 'mode', 'values'}
                    or not isinstance(technology_answers.get('source'), str)
                    or not isinstance(technology_answers.get('project'), str)
                    or technology_answers.get('mode') != command.mode
                    or not isinstance(technology_answers.get('values'), dict)):
                raise ValueError('Gebundene Technologieentscheidungen besitzen keinen gültigen Quellen-, Projekt- und Moduskontext.')
            if technology_answers['values'] and (not technology_answers['source']
                    or not technology_answers['project'].strip()):
                raise ValueError('Nichtleere Technologieentscheidungen benötigen aktuelle Quellen- und Projektidentität.')
            for question_id, decision in technology_answers['values'].items():
                if (not isinstance(question_id, str) or not question_id or not isinstance(decision, dict)
                        or set(decision) - {'selected_evidence_id', 'scope_confirmation', 'quantity_meaning_confirmation'}
                        or not isinstance(decision.get('selected_evidence_id'), str)
                        or decision.get('scope_confirmation') not in (None, 'SAME_PROJECT_TOTAL')
                        or decision.get('quantity_meaning_confirmation') not in (None, 'NETWORK_COUNT')):
                    raise ValueError('Ungültige gebundene Technologieentscheidung im Wizardentwurf.')
        if any(not isinstance(item, dict) or not isinstance(item.get('name'), str)
               or item.get('source') not in {'task', 'architecture', 'reference'}
               for item in value['taskFiles']):
            raise ValueError('Die Quellenliste des Wizardentwurfs ist ungültig.')
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')
    if len(encoded) > MAX_INTAKE_BYTES:
        raise ValueError('Der Wizardentwurf überschreitet die zulässige Speichergröße.')
    content_hash = hashlib.sha256(encoded).hexdigest()
    # Reuse the normal project/tombstone guard and the shared transaction/row lock.
    workflow = WorkflowStatusService(current_project_id()).get(summary=True)
    state = conversation.read()
    existing = state.get('wizard_intake')
    if existing and existing.get('operation_id') == command.operation_id:
        if (existing['content_sha256'] != content_hash or existing['mode'] != command.mode
                or existing.get('base_request_revision') != command.request_revision
                or existing['revision'] != command.revision + 1):
            raise ConcurrentUpdateError('Dieselbe Speicheroperation darf keinen anderen Entwurf enthalten.')
        return deepcopy(existing)
    if existing and existing.get('mode') != command.mode:
        raise ConcurrentUpdateError('Ein Entwurf in einem anderen Wizardmodus ist bereits vorhanden.')
    if command.revision != (existing or {}).get('revision', 0):
        raise ConcurrentUpdateError('Der Wizardentwurf wurde in einem anderen Fenster geändert. Bitte neu laden; lokale Eingaben bleiben erhalten.')
    active_revision = (workflow.get('context', {}).get('wizard_request') or {}).get('revision')
    if command.request_revision != active_revision:
        raise ConcurrentUpdateError('Der Auftrag wurde bereits gestartet. Gespeicherte Ausführung fortsetzen.')
    draft = {
        'schema_version': 1, 'project_id': current_project_id(), 'mode': command.mode,
        'revision': command.revision + 1, 'operation_id': command.operation_id,
        'content_sha256': content_hash, 'state': value, 'step': value['step'],
        'updated_at': datetime.now(timezone.utc).isoformat(), 'status': 'NEW' if initial else 'EDITING',
        'base_request_revision': active_revision,
    }
    state['wizard_intake'] = draft
    conversation.write(state)
    # Touch the existing project record for gallery ordering, without model changes.
    with get_connection() as conn:
        conn.execute('UPDATE engineering_workflow_projects SET updated_at=now() WHERE project_id=%s', (current_project_id(),))
    return deepcopy(draft)


def resume_summary(request, execution, wizard, draft):
    """Small gallery projection; no prompt, attachments or implicit execution."""
    request, execution, wizard, draft = request or {}, execution or {}, wizard or {}, draft or {}
    if request.get('run_id'):
        if (draft.get('status') == 'EDITING' and request.get('revision')
                and draft.get('base_request_revision') == request['revision']):
            return {'phase': 'intake', 'mode': draft['mode'], 'step': draft['step'], 'status': 'EDITING'}
        status = execution.get('state') if execution.get('run_id') == request['run_id'] else wizard.get('status')
        if status not in {'COMPLETED', 'CANCELED'}:
            return {'phase': 'execution', 'mode': wizard.get('mode') or 'full', 'status': status or 'UNKNOWN'}
        return None
    if draft.get('status') in {'NEW', 'EDITING'}:
        return {'phase': 'intake', 'mode': draft['mode'], 'step': draft['step'], 'status': draft['status']}
    return None


def resume(_=None):
    """Metadata-only entry lookup: never transfer the complete editable source."""
    with get_connection() as conn:
        row = conn.execute("""
            SELECT p.context#>>'{wizard_request,run_id}' AS run_id,
                p.context#>>'{wizard_request,revision}' AS request_revision,
                p.context#>>'{agent_execution,run_id}' AS execution_run,
                p.context#>>'{agent_execution,state}' AS execution_state,
                p.context#>>'{agent_wizard_status,status}' AS wizard_status,
                p.context#>>'{agent_wizard_status,mode}' AS wizard_mode,
                (c.state->'wizard_intake') - 'state' AS draft
            FROM engineering_workflow_projects p
            LEFT JOIN engineering_agent_conversations c ON c.project_id=p.project_id
            WHERE p.project_id=%s
        """, (current_project_id(),)).fetchone()
    if not row:
        return None
    return {'has_request': bool(row['run_id']), 'resume': resume_summary({'run_id': row['run_id'], 'revision': row['request_revision']},
                          {'run_id': row['execution_run'], 'state': row['execution_state']},
                          {'mode': row['wizard_mode'], 'status': row['wizard_status']}, row['draft'])}
