"""Durable conversation state, serialized with the existing project transaction.

UI history is presentation only. Decisions, questions and run ownership are
server-owned and cannot be replaced by stale browser history.
"""
from datetime import datetime, timezone, timedelta
from uuid import uuid4
from psycopg.types.json import Jsonb
from backend.nis.agent.api.agent_response import AgentInput
from backend.nis.agent.api.agent_response import InteractiveQuestion
from backend.nis.infrastructure.persistence.db import get_connection
from backend.nis.infrastructure.persistence.db import ConcurrentUpdateError
from backend.nis.engineering.projects.project_context import current_project_id
from backend.nis.agent.tools.model import model_revision
from copy import deepcopy


def _state_defaults(project_id, state):
    return {'conversation_id': project_id, 'current_question': None, 'answered_questions': {},
        'questions': {}, 'active_proposal': None, 'active_workload': None, 'pending_approvals': [],
        'selected_context': {}, 'decisions': {}, **state}


def snapshot(project_id):
    """Read the last committed UI state without creating or reconciling a run.

    Mutating commands still use inspect() and validate model revisions under
    their project transaction. Polling must not acquire that transaction's
    advisory/row locks or hash the complete model while a worker is running.
    """
    with get_connection() as conn:
        row = conn.execute(
            "SELECT state - 'ui_history' - 'wizard_intake' AS state FROM engineering_agent_conversations WHERE project_id=%s",
            (project_id,),
        ).fetchone()
    return _state_defaults(project_id, row['state'] if row else {})


def read():
    with get_connection() as conn:
        conn.execute('INSERT INTO engineering_agent_conversations(project_id) VALUES (%s) ON CONFLICT DO NOTHING', (current_project_id(),))
        state = conn.execute('SELECT state FROM engineering_agent_conversations WHERE project_id=%s FOR UPDATE', (current_project_id(),)).fetchone()['state']
    return _state_defaults(current_project_id(), state)


def write(state):
    with get_connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", ('engineering-project:' + current_project_id(),))
        conn.execute('UPDATE engineering_agent_conversations SET state=%s, modified_at=now() WHERE project_id=%s', (Jsonb(state), current_project_id()))
    return state


def save_runtime_workload(run_id, workload):
    """Persist the resolved engineering workload under its owning conversation turn."""
    state = read()
    if state.get('run_id') != run_id:
        raise ConcurrentUpdateError('Der Engineering-Auftrag gehört nicht mehr zum aktuellen Gesprächslauf.')
    items = state.setdefault('engineering_workloads', {})
    workload_id = str(workload['workload_id'])
    existing = items.get(workload_id) or {}
    items[workload_id] = {**existing, **deepcopy(workload), 'owner_run_id': run_id,
                          'updated_at': datetime.now(timezone.utc).isoformat()}
    state['active_engineering_workload_id'] = workload_id
    # Keep enough recent durable context for follow-ups while bounding the row.
    if len(items) > 40:
        preserve = {workload_id}
        if workload.get('follow_up_of'):
            preserve.add(str(workload['follow_up_of']))
        for key in list(items):
            if len(items) <= 40:
                break
            if key not in preserve:
                items.pop(key, None)
    write(state)
    return items[workload_id]


def reconcile_runtime_model_apply(proposal):
    """Close a direct assistant goal only after its reviewed objects exist.

    Wizard and legacy workload proposals carry no explicit goal evidence and
    continue through their own completion paths.
    """
    acquisition_evidence = next((item for item in proposal.get('evidence') or []
                                 if item.get('source') == 'explicit_periodic_acquisition'
                                 and item.get('engineering_goal_id')), None)
    if acquisition_evidence:
        from backend.nis.agent.tools.periodic_acquisition import reconcile_apply
        return reconcile_apply(proposal, acquisition_evidence)
    recipient_evidence = next((item for item in proposal.get('evidence') or []
                               if item.get('source') == 'explicit_signal_recipient_repair'
                               and item.get('engineering_goal_id')), None)
    if recipient_evidence:
        from backend.nis.agent.tools.repair_execution import reconcile_recipient_apply
        return reconcile_recipient_apply(proposal, recipient_evidence)
    channel_evidence = next((item for item in proposal.get('evidence') or []
                             if item.get('source') == 'explicit_hardware_channel'
                             and item.get('engineering_goal_id')), None)
    if channel_evidence:
        return _reconcile_hardware_channel_apply(proposal, channel_evidence)
    rate_evidence = next((item for item in proposal.get('evidence') or []
                          if item.get('source') == 'explicit_network_bitrate'
                          and item.get('engineering_goal_id')), None)
    if rate_evidence:
        return _reconcile_network_rate_apply(proposal, rate_evidence)
    evidence = next((item for item in proposal.get('evidence') or []
                     if item.get('source') == 'explicit_project_requirement'
                     and item.get('engineering_goal_id')), None)
    if not evidence:
        return False
    if proposal.get('status') != 'APPLIED' or not proposal.get('validation_result', {}).get('valid'):
        raise ValueError('Nur ein angewendeter, validierter Strukturvorschlag kann den Auftrag abschließen.')
    from backend.nis.infrastructure.persistence.repository import ENTITY_SPECS
    from backend.nis.infrastructure.persistence.repository import get_object
    from backend.nis.workflow.services.service import WorkflowStatusService
    goal_id = str(evidence['engineering_goal_id'])
    state = read()
    workload = (state.get('engineering_workloads') or {}).get(goal_id)
    if not workload or workload.get('project_id') != current_project_id():
        raise ConcurrentUpdateError('Der zugehörige Engineering-Auftrag fehlt oder gehört zu einem anderen Projekt.')
    if workload.get('status') == 'COMPLETED':
        return True
    canonical = proposal.get('canonical_ids') or []
    if len(canonical) != len(proposal.get('changes') or []):
        raise ValueError('Der angewendete Vorschlag besitzt keinen vollständigen Core-Nachweis.')
    data_models = (((WorkflowStatusService(current_project_id()).get().get('parameters') or {})
                    .get('engineering_models') or {}).get('DataObject') or [])
    data_by_id = {str(item.get('id')): item for item in data_models}
    for change, item in zip(proposal['changes'], canonical):
        if change['object_type'] != item['object_type']:
            raise ValueError('Die Modellreferenzen stimmen nicht mit dem freigegebenen Vorschlag überein.')
        if item['object_type'] in ENTITY_SPECS:
            persisted = get_object(item['object_type'], item['id'])
        elif item['object_type'] == 'DataObject':
            persisted = data_by_id.get(str(item['id']))
        else:
            raise ValueError('Unerwarteter Objekttyp im Strukturvorschlag.')
        if not persisted or persisted.get('name') != change['data'].get('name'):
            raise ValueError('Ein freigegebenes Modellobjekt ist nach Apply nicht nachweisbar.')
    revision_after = model_revision()
    previous = workload.get('result') or {}
    completion = {'status': 'COMPLETED', 'completed': True,
                  'achieved_outcomes': (workload.get('goal') or {}).get('required_outcomes') or [],
                  'missing_outcomes': [],
                  'evidence_refs': [proposal['proposal_id'], *[str(item['id']) for item in canonical]]}
    workload['status'] = 'COMPLETED'
    workload['evidence'] = completion['evidence_refs']
    workload['result'] = {**previous, 'status': 'APPLIED', 'completion': completion,
                          'proposal_id': proposal['proposal_id'], 'canonical_ids': canonical,
                          'model_revision_after': revision_after,
                          'model_diff': proposal['changes']}
    workload['updated_at'] = datetime.now(timezone.utc).isoformat()
    state['engineering_workloads'][goal_id] = workload
    write(state)
    return True


def _reconcile_hardware_channel_apply(proposal, evidence):
    from backend.nis.infrastructure.persistence.db import flush_model_changes
    from backend.nis.engineering.goal_execution.graph import ModelGraphService
    from backend.nis.engineering.goal_execution.commands import checked_port
    from backend.nis.engineering.capacity.service import CapacityTimingService
    from backend.nis.engineering.capacity.service import PreflightService

    if (proposal.get('proposal_type') != 'HARDWARE_CHANNEL' or proposal.get('status') != 'APPLIED'
            or not proposal.get('validation_result', {}).get('valid')):
        raise ValueError('Der Hardwarekanal muss geprüft und übernommen sein.')
    goal_id = str(evidence['engineering_goal_id'])
    state = read()
    workload = (state.get('engineering_workloads') or {}).get(goal_id)
    if (not workload or workload.get('project_id') != current_project_id()
            or workload.get('goal', {}).get('goal_type') != 'EXTEND_HARDWARE'):
        raise ConcurrentUpdateError('Der zugehörige Hardwareauftrag fehlt im aktuellen Projekt.')
    canonical = proposal.get('canonical_ids') or []
    if len(canonical) != 1 or canonical[0]['object_type'] != 'HardwareNetworkInterface':
        raise ValueError('Der einzelne angeforderte Hardwarekanal ist nicht nachweisbar.')
    graph = ModelGraphService.load()
    interface = graph.hni[str(canonical[0]['id'])]
    if (str(interface['hardware_node_id']) != evidence['hardware_id']
            or interface['controller_ref'] != evidence['controller_id']
            or interface['channel_index'] != evidence['channel_index']):
        raise ValueError('Der übernommene Hardwarekanal passt nicht zum geprüften Auftrag.')
    checked_port(graph, interface, require_network=False)
    resource = next((p for p in graph.resources.get('PhysicalPort', [])
                     if p['id'] == interface['physical_port_ref']
                     and p['hardware_interface_ref'] == str(interface['id'])), None)
    if not resource:
        raise ValueError('Die kanonische physische Portressource fehlt.')
    flush_model_changes(actor='local-human', reason='Bestätigten Hardwarekanal mit physischem Anschluss übernommen.')
    capacity = CapacityTimingService(current_project_id()).calculate(persist=True)
    preflight = PreflightService(current_project_id()).run()
    capacity_id = str(capacity.get('id') or capacity.get('snapshot_id') or '')
    preflight_id = str(preflight.get('snapshot_id') or '')
    checked = bool(capacity_id and preflight_id and preflight.get('capacity_snapshot_id') == capacity_id
                   and isinstance((capacity.get('results') or {}).get('timing'), dict))
    supported = {'hardware_resolved': True, 'capability_verified': True, 'channel_available': True,
                 'physical_interface_persisted': True, 'port_validated': True, 'dependent_assessments_checked': checked}
    required = workload['goal']['required_outcomes']
    missing = [key for key in required if supported.get(key) is not True]
    refs = [proposal['proposal_id'], str(interface['id']), resource['id'], *[s for s in (capacity_id, preflight_id) if s]]
    completion = {'status': 'BLOCKED_WITH_EXPLICIT_CAUSE' if missing else 'COMPLETED',
                  'completed': not missing, 'achieved_outcomes': [key for key in required if supported.get(key) is True],
                  'missing_outcomes': missing, 'evidence_refs': refs}
    workload['status'] = completion['status']
    workload['evidence'] = refs
    workload['failure'] = ({'code': 'DEPENDENT_ASSESSMENTS_MISSING',
                            'message': 'Der Hardwarekanal ist angelegt; abhängige Kapazitäts-, Timing- oder Preflight-Prüfungen sind noch nicht vollständig nachgewiesen.'} if missing else None)
    workload['result'] = {**(workload.get('result') or {}), 'status': 'APPLIED', 'completion': completion,
        'proposal_id': proposal['proposal_id'], 'canonical_ids': canonical, 'model_diff': proposal['changes'],
        'model_revision_after': model_revision(), 'dependent_results': {
            'capacity_snapshot_id': capacity_id, 'capacity_status': capacity.get('status'),
            'preflight_snapshot_id': preflight_id, 'preflight_status': preflight.get('preflight_status'),
            'preflight_ready_for_simulation': preflight.get('ready_for_simulation'),
            'port_validation': {'valid': True, 'hardware_interface_id': str(interface['id']), 'physical_port_id': resource['id']},
            'scope': 'Unconnected hardware channel; assessment status is not a communication or functional timing release.'}}
    workload['updated_at'] = datetime.now(timezone.utc).isoformat()
    state['engineering_workloads'][goal_id] = workload
    write(state)
    return True


def _reconcile_network_rate_apply(proposal, evidence):
    """Recalculate both dependent analyses after a reviewed rate change."""
    if proposal.get('status') != 'APPLIED' or not proposal.get('validation_result', {}).get('valid'):
        raise ValueError('Die LIN-Änderung muss geprüft und übernommen sein.')
    from backend.nis.workflow.services.service import WorkflowStatusService
    from backend.nis.engineering.capacity.service import CapacityTimingService
    from backend.nis.engineering.capacity.service import PreflightService
    from backend.nis.agent.runtime.completion import CompletionEvaluator

    network_id = str(evidence['network_id'])
    rate = int(evidence['bitrate_bps'])
    parameters = WorkflowStatusService(current_project_id()).get()['parameters']
    network = next((item for item in parameters.get('networks', [])
                    if str(item.get('id')) == network_id), None)
    if not network or network.get('bitrate') != rate or str(network.get('technology') or '').upper() != 'LIN':
        raise ValueError('Die freigegebene LIN-Bitrate ist im kanonischen Modell nicht nachweisbar.')
    state = read()
    goal_id = str(evidence['engineering_goal_id'])
    workload = (state.get('engineering_workloads') or {}).get(goal_id)
    if not workload or workload.get('project_id') != current_project_id():
        raise ConcurrentUpdateError('Der gespeicherte Engineering-Auftrag zur LIN-Änderung fehlt.')
    if workload.get('status') == 'COMPLETED':
        return True
    capacity = CapacityTimingService(current_project_id()).calculate(persist=True)
    preflight = PreflightService(current_project_id()).run()
    capacity_id = str(capacity.get('id') or capacity.get('snapshot_id') or '')
    preflight_id = str(preflight.get('snapshot_id') or '')
    if not capacity_id or not preflight_id:
        raise ValueError('Kapazitäts- oder Preflight-Snapshot fehlt nach der Netzänderung.')
    revision_after = model_revision()
    result = workload.get('result') or {}
    evidence_refs = [proposal['proposal_id'], network_id, capacity_id, preflight_id]
    completion = CompletionEvaluator().evaluate_configuration_apply(
        workload.get('goal') or {}, capacity, preflight, evidence_refs=evidence_refs)
    dependent = {'network_id': network_id, 'bitrate_bps': rate,
                 'capacity_snapshot_id': capacity_id, 'capacity_status': capacity.get('status'),
                 'capacity_findings': capacity.get('findings') or [],
                 'preflight_snapshot_id': preflight_id,
                 'preflight_status': preflight.get('preflight_status'),
                 'preflight_ready_for_simulation': preflight.get('ready_for_simulation'),
                 'preflight_findings': preflight.get('findings') or [],
                 'completion': completion}
    workload['status'] = completion['status']
    workload['evidence'] = evidence_refs
    workload['result'] = {**result, 'status': 'APPLIED', 'completion': completion,
                          'proposal_id': proposal['proposal_id'],
                          'model_revision_after': revision_after,
                          'model_diff': proposal['changes'],
                          'dependent_results': dependent}
    workload['updated_at'] = datetime.now(timezone.utc).isoformat()
    state['engineering_workloads'][goal_id] = workload
    write(state)
    proposal['dependent_results'] = dependent
    return True


def inspect():
    state = read()
    revision = model_revision()
    for question in state['questions'].values():
        if question['status'] == 'OPEN' and question.get('model_revision') != revision and not str(question.get('decision_key', '')).startswith('goal:'):
            question['status'] = 'OUTDATED'
        elif question['status'] == 'OPEN' and question.get('expires_at', '') < datetime.now(timezone.utc).isoformat():
            question['status'] = 'EXPIRED'
    for decision in state['decisions'].values():
        if decision.get('review_on_change') and decision.get('model_revision') != revision:
            decision['status'] = 'NEEDS_REVIEW'
    current_question = state['questions'].get(state.get('current_question'))
    if current_question and current_question.get('status') != 'OPEN':
        # Preserve the historical question but do not block resume on a prompt
        # that the client correctly no longer offers for answering.
        state['current_question'] = None
    if state['pending_approvals']:
        with get_connection() as conn:
            rows = conn.execute('SELECT proposal_id, engineering_contract FROM engineering_ai_proposals WHERE project_id=%s AND proposal_id::text = ANY(%s)',
                (current_project_id(), state['pending_approvals'])).fetchall()
        state['pending_approvals'] = [str(row['proposal_id']) for row in rows if row['engineering_contract'].get('status') not in {'APPLIED', 'REJECTED'}]
    return write(state)


def begin(prompt, context, raw_input=None, wizard_command=None):
    state = inspect()
    now = datetime.now(timezone.utc)
    command = descriptor = wizard = None
    if wizard_command is not None:
        from backend.nis.agent.tools.wizard_commands import WizardCommand
        from backend.nis.agent.tools.wizard_commands import resolve_request
        from backend.nis.agent.tools.wizard_commands import receipt
        from backend.nis.agent.tools.wizard_commands import command_fingerprint
        from backend.nis.workflow.services.service import WorkflowStatusService
        command = WizardCommand.model_validate(wizard_command)
        if raw_input is not None:
            input_type = AgentInput.model_validate(raw_input).type
            if command.action != 'CONTINUE' or input_type not in {'RESUME', 'QUESTION_ANSWER', 'SKIP_QUESTION'}:
                raise ValueError('Dieses Wizardkommando unterstützt nur Fortsetzung oder eine gespeicherte Antwort.')
        operation_fingerprint = command_fingerprint(command, prompt, raw_input)
        workflow = WorkflowStatusService(current_project_id())
        saved = workflow.get(summary=True)
        operations = state.get('wizard_operations') or {}
        previous_operation = operations.get(command.operation_id)
        if previous_operation:
            if previous_operation.get('run_id') != command.run_id or previous_operation.get('command_fingerprint') != operation_fingerprint:
                raise ConcurrentUpdateError('Diese Operations-ID gehört zu einem anderen Auftrag.')
            return {'duplicate': True, 'run_id': state.get('run_id'), 'prompt': state.get('current_requirement', ''),
                    'context': context.model_dump(), 'wizard_receipt': {**previous_operation, 'duplicate': True}}
        if command.action != 'START' and not (command.wizard_context or {}).get('engineering_draft_ref'):
            from backend.nis.agent.tools.structured_project_draft import assert_current
            assert_current(state, (saved.get('context') or {}).get('agent_wizard_status') or {})
        descriptor, wizard = resolve_request(command, prompt, saved.get('context') or {}, current_project_id())
        if (command.action == 'CONTINUE' and (saved.get('context', {}).get('wizard_request') or {}).get('version') != 2
                and saved.get('artifact_checks', {}).get('engineering_model', {}).get('complete')):
            wizard['model_request_revision'] = descriptor['revision']
        prompt = descriptor['prompt']
        if command.action == 'START' and saved.get('context', {}).get('wizard_request', {}).get('revision') == descriptor['revision']:
            state['wizard_operations'] = dict(list({**operations, command.operation_id: {
                **receipt(command, descriptor, duplicate=True), 'command_fingerprint': operation_fingerprint}}.items())[-100:])
            write(state)
            return {'duplicate': True, 'run_id': state.get('run_id'), 'prompt': prompt,
                    'context': context.model_dump(), 'wizard_receipt': receipt(command, descriptor, duplicate=True)}
        if command.action == 'CONTINUE' and raw_input is None:
            if state.get('current_question'):
                raise ValueError('Bitte zuerst die gespeicherte offene Frage beantworten.')
            # Restore durable decisions and proposal ownership, without using a
            # prose continuation as a new user requirement.
            raw_input = {'type': 'RESUME'}
            state['current_requirement'] = prompt
            state['selected_context'] = {'active_view': context.active_view, 'selected_object_refs': context.selected_object_refs}
        context = context.model_copy(update={'wizard_request': {**descriptor,
            'model_review_required': wizard.get('model_request_revision') != descriptor['revision'],
            'model_refinement_required': wizard.get('model_refinement_revision') == descriptor['revision']}, 'current_workload': None})
        state['active_workload'] = None
    if state.get('run_id') and state.get('lease_until', '') > now.isoformat():
        raise ConcurrentUpdateError('In diesem Gespräch läuft bereits ein Auftrag. Bitte dessen Antwort abwarten.')
    selected = {'active_view': context.active_view, 'selected_object_refs': context.selected_object_refs}
    # A plain affirmative answers only one explicit, pending goal option.
    # General chat prose, model tool arguments and UI history cannot grant this authority.
    if raw_input is None and str(prompt).strip().casefold().rstrip('.!') in {'ja', 'yes', 'umsetzen', 'ausführen'}:
        question = state['questions'].get(state.get('current_question'), {})
        candidates = [o for o in question.get('options', []) if o['id'] != 'DEFER' and not o.get('disabled')]
        if str(question.get('decision_key', '')).startswith('goal:') and question.get('status') == 'OPEN' and question.get('selection_mode') == 'SINGLE' and len(candidates) == 1:
            raw_input = {'type': 'QUESTION_ANSWER', 'question_id': question['id'], 'selected_options': [candidates[0]['id']]}
    if raw_input is not None and AgentInput.model_validate(raw_input).type == 'FINDING_ACTION':
        finding_id = AgentInput.model_validate(raw_input).finding_id
        finding = state.get('findings', {}).get(finding_id)
        if not finding:
            raise LookupError('Das Finding ist nicht mehr verfügbar.')
        prompt = 'Schlage eine fachlich begründete Maßnahme zu diesem Finding vor. Prüfe die betroffenen Objekte und erzeuge Änderungen ausschließlich als Review-Vorschlag. Finding: ' + finding.get('text', '')
        state.update(current_requirement=prompt, current_question=None, answered_questions={}, active_proposal=None, active_workload=None)
        for question in state['questions'].values():
            if question['status'] == 'OPEN':
                question['status'] = 'OUTDATED'
    elif raw_input is not None and AgentInput.model_validate(raw_input).type == 'RESUME':
        if not state.get('current_requirement') or state['current_question']:
            raise ValueError('Bitte zuerst die offene Frage beantworten oder eine Anforderung eingeben.')
        if state['selected_context'] != selected and not command and not str(state.get('active_workload', '')).startswith('goal-'):
            raise ConcurrentUpdateError('Der Kontext hat sich geändert. Bitte die Anforderung erneut stellen.')
        prompt = state['current_requirement']
    elif raw_input is not None:
        answer = AgentInput.model_validate(raw_input)
        question = state['questions'].get(answer.question_id)
        if not question or question['status'] != 'OPEN' or state['current_question'] != answer.question_id:
            raise ConcurrentUpdateError('Diese Frage ist nicht mehr offen. Bitte den aktuellen Gesprächsstand laden.')
        if state['selected_context'] != selected and not command and not str(question.get('decision_key', '')).startswith('goal:'):
            raise ConcurrentUpdateError('Der Auswahlkontext hat sich geändert. Bitte die Anforderung im neuen Kontext stellen.')
        options = {o['id']: o for o in question['options']}
        ids = answer.selected_options
        if answer.type == 'SKIP_QUESTION':
            if question['required']:
                raise ValueError('Diese Engineering-Entscheidung ist erforderlich.')
            question['status'] = 'SKIPPED'
        else:
            if not ids or len(ids) != len(set(ids)) or any(i not in options or options[i]['disabled'] for i in ids):
                raise ValueError('Bitte gültige verfügbare Optionen auswählen.')
            if question['selection_mode'] == 'SINGLE' and len(ids) != 1:
                raise ValueError('Genau eine Option ist erforderlich.')
            question['status'] = 'ANSWERED'
        question['selected_options'] = ids
        key = question.get('decision_key', answer.question_id)
        if str(key).startswith('wizard-model-confirm:'):
            binding = question.get('wizard_model_confirmation') or {}
            if (not command or command.action != 'CONTINUE' or command.automatic
                    or binding.get('run_id') != descriptor['run_id']
                    or binding.get('request_revision') != descriptor['revision']
                    or binding.get('model_revision') != model_revision()
                    or not saved.get('artifact_checks', {}).get('engineering_model', {}).get('complete')):
                raise ConcurrentUpdateError('Diese Modellbestätigung ist veraltet oder benötigt eine ausdrückliche Antwort im aktuellen Auftrag.')
            if ids == ['confirm_current_model']:
                wizard['model_request_revision'] = descriptor['revision']
                wizard['model_confirmed_revision'] = binding['model_revision']
                wizard.pop('model_refinement_revision', None)
            elif ids == ['refine_requirement']:
                wizard['model_refinement_revision'] = descriptor['revision']
            else:
                raise ValueError('Die Modellbestätigung benötigt eine eindeutige Entscheidung.')
            context = context.model_copy(update={'wizard_request': {**context.wizard_request,
                'model_review_required': wizard.get('model_request_revision') != descriptor['revision'],
                'model_refinement_required': wizard.get('model_refinement_revision') == descriptor['revision']}})
        state['answered_questions'][key] = {'question_id': answer.question_id, 'selected_options': ids,
            'labels': [options[i]['label'] for i in ids], 'status': question['status'],
            **({'wizard_model_confirmation': binding} if str(key).startswith('wizard-model-confirm:') else {})}
        if str(key).startswith('goal:'):
            from backend.nis.engineering.goal_execution.service import answer as answer_goal
            _, workload_id, decision_id = key.split(':', 2)
            answer_goal(workload_id, decision_id, ids, actor='conversation-user')
            state['active_workload'] = workload_id
        state['current_question'] = None
        prompt = state.get('current_requirement', '')
    else:
        for question in state['questions'].values():
            if question['status'] == 'OPEN':
                question['status'] = 'OUTDATED'
        if not command or command.action != 'AMEND':
            state['answered_questions'] = {}
        state['current_question'] = None
        state['current_requirement'] = prompt
        state['active_proposal'] = None
        if str(state.get('active_workload', '')).startswith('goal-'):
            import re
            if re.fullmatch(r'\s*(?:weiter|fortsetzen|erneut prüfen|resume|continue)\s*[.!]?\s*', prompt, re.I):
                raw_input = {'type': 'RESUME'}
                prompt = state.get('goal_requirement') or context.current_requirement or prompt
                state['current_requirement'] = prompt
            else:
                state['active_workload'] = None
                context = context.model_copy(update={'current_workload': None})
    state['selected_context'] = selected
    if command:
        if command.action == 'AMEND':
            from backend.nis.agent.tools import proposal_service as proposal_service
            remaining = []
            for proposal_id in state.get('pending_approvals', []):
                proposal = proposal_service.get(proposal_id)
                if proposal.get('proposal_type') not in {'WIZARD_ENGINEERING_MODEL', 'WIZARD_ROUTING', 'WIZARD_NETWORK_TOPOLOGY', 'CAPACITY_NETWORK_REPAIR'}:
                    remaining.append(proposal_id)
                    continue
                if proposal.get('status') not in {'APPLIED', 'REJECTED'}:
                    proposal_service.review(proposal_id, revision=proposal['revision'], decision='reject',
                        actor='wizard-request-amendment', trace_id=str(uuid4()))
            state['pending_approvals'] = remaining
            state['active_proposal'] = None
        wizard = {**wizard, 'status': 'RUNNING',
            'resume_count': int(wizard.get('resume_count') or 0) + int(command.action == 'CONTINUE'),
            'automatic_resume_count': int(wizard.get('automatic_resume_count') or 0) + int(command.automatic)}
        from backend.nis.agent.tools.structured_project_draft import capture
        capture(state, descriptor, wizard)
        updates = {'wizard_request': descriptor, 'agent_wizard_status': wizard}
        if command.action == 'START' and isinstance(wizard.get('engineering_wizard_settings'), dict):
            updates['engineering_wizard_settings'] = wizard.pop('engineering_wizard_settings')
        workflow.set_context(updates, summary=True)
        state['current_requirement'] = prompt = descriptor['prompt']
        state['wizard_request'] = {key: descriptor[key] for key in ('run_id', 'revision', 'target')}
        if command.action == 'START' and state.get('wizard_intake'):
            state['wizard_intake'] = {**state['wizard_intake'], 'status': 'STARTED', 'run_id': command.run_id}
        state['wizard_operations'] = dict(list({**(state.get('wizard_operations') or {}),
            command.operation_id: {**receipt(command, descriptor), 'command_fingerprint': operation_fingerprint}}.items())[-100:])
    elif ('Strukturierte Vorgaben fuer den Engineering-Agenten:' in prompt
            and 'per Wizard-Uebernehmen bestaetigt' in prompt):
        import re
        import hashlib
        from backend.nis.workflow.services.service import WorkflowStatusService
        from backend.nis.agent.tools.wizard_commands import canonical_wizard_prompt
        canonical_prompt = canonical_wizard_prompt(prompt)
        request_contract = {'version': 1, 'prompt': canonical_prompt,
            'sha256': hashlib.sha256(canonical_prompt.encode('utf-8')).hexdigest()}
        workflow = WorkflowStatusService(current_project_id())
        saved = workflow.get(summary=True)
        if saved.get('context', {}).get('wizard_request') != request_contract:
            workflow.set_context({'wizard_request': request_contract}, summary=True)
    state['run_id'] = str(uuid4())
    from backend.nis.agent.context.input_adapter import adapt_input
    envelope = adapt_input(prompt, context, run_id=state['run_id'], raw_input=raw_input,
        operation_id=command.operation_id if command else None,
        revision=descriptor['revision'] if descriptor else None)
    state['input_envelope'] = envelope.model_dump(mode='json')
    state['lease_until'] = (now + timedelta(seconds=300)).isoformat()
    write(state)
    if command:
        from backend.nis.agent.tools.run_status import WizardExecutionTracker
        WizardExecutionTracker(current_project_id(), command.run_id, owner_turn_id=state['run_id']).started()
    restored = context.model_copy(update={'current_requirement': prompt, 'input_envelope': envelope,
        'project_draft_id': (state.get('engineering_draft') or {}).get('draft_id'),
        'project_draft_revision': (state.get('engineering_draft') or {}).get('revision'),
        'current_workload': state.get('active_workload') if raw_input else context.current_workload,
        'answered_questions': state['answered_questions'], 'active_proposal': state.get('active_proposal') if raw_input else None,
        'unresolved_findings': [{**finding, 'decision':state['decisions'].get(finding_id, {'status':'OPEN'})}
            for finding_id, finding in list(state.get('findings', {}).items())[-100:]]})
    result = {'run_id': state['run_id'], 'prompt': prompt, 'context': restored.model_dump()}
    if command:
        result['wizard_receipt'] = receipt(command, descriptor)
    return result


def record_event(run_id, event):
    state = read()
    if state.get('run_id') != run_id:
        raise ConcurrentUpdateError('Dieser Agentenlauf ist abgelaufen.')
    with get_connection() as conn:
        conn.execute('INSERT INTO engineering_agent_responses(project_id, response_id, body) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING',
            (current_project_id(), event['id'], Jsonb(event)))
    event = deepcopy(event)
    if event['type'] in {'RESULT', 'ERROR', 'APPROVAL', 'VALIDATION'}:
        state['durable_response_ids'] = list(dict.fromkeys([*state.get('durable_response_ids', []), event['id']]))[-40:]
    if len(event.get('text', '')) > 700 or event.get('metadata', {}).get('details') is not None:
        event['text'] = event.get('text', '')[:700]
        event.setdefault('metadata', {}).pop('details', None)
        event['metadata']['detail_id'] = event['id']
    if event.get('question'):
        question = InteractiveQuestion.model_validate(event['question']).model_dump()
        question.update(model_revision=model_revision(), decision_key=event.get('metadata', {}).get('decision_key', question['id']),
            expires_at=(datetime.now(timezone.utc) + timedelta(days=1)).isoformat())
        if str(question['decision_key']).startswith('wizard-model-confirm:'):
            binding = event.get('metadata', {}).get('wizard_model_confirmation') or {}
            request = state.get('wizard_request') or {}
            if (binding.get('model_revision') != question['model_revision']
                    or binding.get('request_revision') != request.get('revision')
                    or binding.get('run_id') != request.get('run_id')):
                raise ConcurrentUpdateError('Der Modellstand hat sich vor der Bestätigungsfrage geändert.')
            question['wizard_model_confirmation'] = binding
        state['questions'][question['id']] = question
        state['current_question'] = question['id']
        # Bound snapshots while preserving the currently open question.
        state['questions'] = dict(list(state['questions'].items())[-100:])
    if event.get('proposal'):
        state['active_proposal'] = event['proposal']['proposal_id']
        state['pending_approvals'] = list(dict.fromkeys([*state['pending_approvals'], state['active_proposal']]))[-100:]
    workload_id = (event.get('workload') or {}).get('workload_id')
    if isinstance(workload_id, str) and workload_id.strip():
        state['active_workload'] = workload_id
        if workload_id.startswith('goal-'):
            state['goal_requirement'] = state['current_requirement']
    if event['type'] == 'FINDING':
        state.setdefault('findings', {})[event['id']] = event
        state['findings'] = dict(list(state['findings'].items())[-100:])
    write(state)
    return event


def response_detail(response_id):
    with get_connection() as conn:
        row = conn.execute('SELECT body FROM engineering_agent_responses WHERE project_id=%s AND response_id=%s', (current_project_id(), response_id)).fetchone()
    if not row:
        raise LookupError('Die Antwort ist in diesem Projekt nicht vorhanden.')
    return row['body']


def finish(run_id):
    state = read()
    if state.get('run_id') == run_id:
        state['run_id'] = None
        write(state)


def renew(run_id, seconds=300):
    lease_until = (datetime.now(timezone.utc) + timedelta(seconds=max(60, int(seconds)))).isoformat()
    # Change only the lease field: replacing the complete JSON document from
    # the heartbeat could discard a simultaneously stored agent event.
    with get_connection() as conn:
        row = conn.execute(
            """
            UPDATE engineering_agent_conversations
            SET state = jsonb_set(state, '{lease_until}', to_jsonb(%s::text), true),
                modified_at = now()
            WHERE project_id = %s AND state->>'run_id' = %s
            RETURNING project_id
            """,
            (lease_until, current_project_id(), run_id),
        ).fetchone()
    return row is not None


def decide(finding_id, decision, rationale, review_on_change):
    state = inspect()
    if finding_id not in state.get('findings', {}):
        raise LookupError('Finding ist in diesem Gespräch nicht vorhanden.')
    if decision not in {'MITIGATE', 'ACCEPTED_RISK', 'DEFERRED'}:
        raise ValueError('Unbekannte Entscheidung.')
    if decision == 'ACCEPTED_RISK' and (not isinstance(rationale, str) or len(rationale.strip()) < 10):
        raise ValueError('Bitte die Risikoübernahme mit mindestens 10 Zeichen begründen.')
    state['decisions'][finding_id] = {'status': decision, 'rationale': str(rationale)[:4000],
        'review_on_change': bool(review_on_change), 'model_revision': model_revision(),
        'created_at': datetime.now(timezone.utc).isoformat()}
    return write(state)['decisions'][finding_id]


def _history_proposal_references(messages):
    """A chat cache carries references, never partial human-review contents."""
    result = deepcopy(messages)
    for message in result:
        for part in message.get('parts', []):
            data = part.get('data') if isinstance(part, dict) else None
            proposal = data.get('proposal') if isinstance(data, dict) else None
            if not isinstance(proposal, dict) or not proposal.get('proposal_id'):
                continue
            data['proposal'] = {
                **{key: proposal[key] for key in ('proposal_id', 'proposal_type', 'revision', 'status', 'workload_id') if key in proposal},
                'rationale': str(proposal.get('rationale', ''))[:2000],
                'content_state': 'REFERENCE',
                'change_count': proposal.get('change_count', len(proposal.get('changes') or [])),
                'canonical_count': proposal.get('canonical_count', len(proposal.get('canonical_ids') or [])),
                'changes': [], 'canonical_ids': [], 'assumptions': [], 'validation_result': {},
            }
    return result


def history(messages=None, *, clear=False):
    state = read()
    if clear:
        state['ui_history'] = []
        state['durable_response_ids'] = []
        state['ui_updated_at'] = int(datetime.now(timezone.utc).timestamp() * 1000)
        write(state)
    elif messages is not None:
        if not isinstance(messages, list) or len(messages) > 60:
            raise ValueError('Der UI-Verlauf ist auf 60 Nachrichten begrenzt.')
        existing = {m['id']: m for m in state.get('ui_history', [])}
        for message in messages:
            if not isinstance(message, dict) or not isinstance(message.get('id'), str) or message.get('role') not in {'user', 'assistant'} or not isinstance(message.get('parts'), list) or len(message['parts']) > 150:
                raise ValueError('Ungültige UI-Nachricht.')
            for part in message['parts']:
                if not isinstance(part, dict) or not isinstance(part.get('type'), str):
                    raise ValueError('Ungültiger Nachrichteninhalt.')
                if part['type'] == 'data-engineering':
                    data = part.get('data')
                    if not isinstance(data, dict):
                        raise ValueError('Ungültige Engineering-Antwort.')
                    if data.get('type') not in {'CONTEXT', 'HEARTBEAT'}:
                        from backend.nis.agent.api.agent_response import validate_response
                        if 'run_id' in data:
                            data.setdefault('metadata', {})['run_id'] = data.pop('run_id')
                        if data.get('type') in {'QUESTION','SINGLE_SELECT','MULTI_SELECT'} and not data.get('question'):
                            data['question'] = {'id':data.pop('question_id', str(uuid4())), 'question':data.get('text',''),
                                'selection_mode':'MULTI' if data['type']=='MULTI_SELECT' else 'SINGLE',
                                'options':[{**{k:v for k,v in o.items() if k!='value'},'id':o.get('id') or o.get('value')} for o in data.pop('options',[])]}
                        part['data'] = validate_response(data)
            previous = existing.get(message['id'])
            # A stale browser cannot erase parts of an already completed response.
            if previous is None or len(message['parts']) > len(previous['parts']):
                existing[message['id']] = message
        complete_questions = {_question_id(part) for message in existing.values() if not message['id'].startswith('restored-question-') for part in message['parts']}
        complete_responses = {part.get('data', {}).get('id') for message in existing.values()
            if not message['id'].startswith('restored-response-') for part in message['parts']
            if part.get('type') == 'data-engineering' and isinstance(part.get('data'), dict)}
        existing = {key: message for key, message in existing.items()
                    if not (key.startswith('restored-response-') and key.removeprefix('restored-response-') in complete_responses)}
        state['ui_history'] = _history_proposal_references([message for message in existing.values() if not (message['id'].startswith('restored-question-') and message['id'].removeprefix('restored-question-') in complete_questions)][-60:])
        state['ui_updated_at'] = int(datetime.now(timezone.utc).timestamp() * 1000)
        write(state)
    result = _history_proposal_references(state.get('ui_history', []))
    # The execution worker survives a disconnected stream. Recover its results
    # from authoritative responses, rather than relying on a browser PUT.
    present = {part.get('data', {}).get('id') for message in result for part in message.get('parts', [])
               if part.get('type') == 'data-engineering' and isinstance(part.get('data'), dict)}
    for response_id in state.get('durable_response_ids', []) if not clear else []:
        if response_id in present:
            continue
        response = response_detail(response_id)
        result.append({'id': 'restored-response-' + response_id, 'role': 'assistant',
                       'parts': [{'type': 'data-engineering', 'data': response}]})
    result = _history_proposal_references(result)
    question_id = state.get('current_question')
    if not clear and question_id and not any(_question_id(part) == question_id for message in result for part in message['parts']):
        question = state['questions'][question_id]
        clean = {key:value for key,value in question.items() if key in InteractiveQuestion.model_fields}
        from backend.nis.agent.api.agent_response import AgentResponse
        response = AgentResponse(type='MULTI_SELECT' if question['selection_mode']=='MULTI' else 'SINGLE_SELECT', question=clean).model_dump(mode='json', exclude_none=True)
        result.append({'id':f'restored-question-{question_id}', 'role':'assistant', 'parts':[{'type':'data-engineering', 'data':response}]})
    return {'messages':result[-60:], 'updatedAt':state.get('ui_updated_at') or (int(datetime.now(timezone.utc).timestamp() * 1000) if result else None)}


def _question_id(part):
    data = part.get('data') if isinstance(part, dict) and part.get('type') == 'data-engineering' else None
    question = data.get('question') if isinstance(data, dict) else None
    return question.get('id') if isinstance(question, dict) else None
