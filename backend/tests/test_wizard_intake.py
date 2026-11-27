"""Project-bound wizard recovery through real isolated persistence and APIs."""
from copy import deepcopy
from uuid import uuid4

from backend.nis.agent.api.tool_contract import Permission
from backend.nis.agent.tools import conversation, wizard_intake
from backend.nis.agent.tools.runtime import ToolAuthority, execute
from backend.nis.app import create_app
from backend.nis.workflow.services.service import WorkflowStatusService


def full_state(step=3):
    binding = {'source': 'Originalquelle', 'values': {}}
    return {
        'taskText': 'Zwei Sensoren, ein Controller und zwei Aktoren.\nOriginal bleibt unverändert.',
        'notes': 'Zusätzliche Angabe', 'taskFiles': [], 'step': step,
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


def action(authority, state, revision=0, operation=None, **extra):
    return execute(authority, 'save_wizard_intake', Permission.GENERATE_PROPOSAL,
                   {'mode': 'full', 'revision': revision, 'operation_id': operation or uuid4().hex,
                    'state': state, **extra}, wizard_intake.save)


def test_saved_input_survives_new_app_instance_without_creating_a_request_or_model():
    authority = ToolAuthority('intake-' + uuid4().hex)
    state = full_state()
    saved = action(authority, state)
    assert saved.success, saved.findings
    result = create_app().test_client().get('/api/engineering/agent/wizard-intake?mode=full',
                                           headers={'X-Project-ID': authority.project_id})
    assert result.status_code == 200
    assert result.json['data']['state'] == state
    assert result.json['data']['revision'] == 1
    assert 'wizard_intake' not in conversation.snapshot(authority.project_id)
    workflow = execute(authority, 'workflow', Permission.READ_MODEL, {},
                       lambda _: WorkflowStatusService(authority.project_id).get(summary=True)).data
    assert not workflow['context'].get('wizard_request')
    assert workflow['artifact_checks']['engineering_model']['counts']['hardware_nodes'] == 0
    listing = create_app().test_client().get('/api/engineering/projects').json
    row = next(item for item in listing['items'] if item['project_id'] == authority.project_id)
    assert row['wizard_resume'] == {'phase': 'intake', 'mode': 'full', 'step': 3, 'status': 'EDITING'}
    assert 'taskText' not in str(row)


def test_duplicate_write_and_stale_tab_do_not_overwrite_the_project():
    authority = ToolAuthority('intake-cas-' + uuid4().hex)
    operation = uuid4().hex
    first = action(authority, full_state(), operation=operation)
    repeated = action(authority, full_state(), operation=operation)
    assert first.success and repeated.data == first.data
    changed = full_state(4)
    assert not action(authority, changed, operation=operation).success
    stale = action(authority, changed, revision=0)
    assert not stale.success and stale.status.value == 'CONFLICT'
    second = action(authority, changed, revision=1)
    assert second.success and second.data['revision'] == 2


def test_scope_permissions_unknown_fields_and_invalid_steps_are_rejected():
    authority = ToolAuthority('intake-scope-' + uuid4().hex)
    assert action(authority, full_state()).success
    other = ToolAuthority('intake-other-' + uuid4().hex)
    assert execute(other, 'read', Permission.READ_MODEL, {}, wizard_intake.inspect).data is None
    denied = ToolAuthority(authority.project_id, permissions=frozenset({Permission.READ_MODEL}))
    assert not action(denied, full_state(), revision=1).success
    assert not action(authority, {**full_state(), 'wizard_request': {'accepted': True}}, revision=1).success
    assert not action(authority, full_state(5), revision=1).success
    assert not action(authority, {**full_state(), 'taskFiles': [None]}, revision=1).success
    assert not action(authority, full_state(), revision=1, project_id=other.project_id).success
    assert not execute(authority, 'read', Permission.READ_MODEL, {'mode': 'can'}, wizard_intake.inspect).success


def test_api_requires_the_existing_csrf_session_and_creates_an_empty_resumable_entry():
    client = create_app().test_client()
    project = 'intake-api-' + uuid4().hex
    payload = {'mode': 'full', 'revision': 0, 'operation_id': uuid4().hex,
               'state': {'taskText': '', 'taskFiles': [], 'step': 0}}
    headers = {'X-Project-ID': project}
    assert client.put('/api/engineering/agent/wizard-intake', json=payload, headers=headers).status_code == 403
    session = client.get('/api/engineering/agent/review-session').json
    headers.update({'X-Review-CSRF': session['csrf_token'], 'X-Human-Review': 'confirmed'})
    saved = client.put('/api/engineering/agent/wizard-intake', json=payload, headers=headers)
    assert saved.status_code == 200, saved.json
    entry = client.get('/api/engineering/agent/wizard-intake?view=resume', headers=headers).json['data']
    assert entry == {'has_request': False, 'resume': {'phase': 'intake', 'mode': 'full', 'step': 0, 'status': 'NEW'}}


def test_started_request_blocks_late_autosave_but_explicit_revision_bound_edits_can_resume():
    authority = ToolAuthority('intake-run-' + uuid4().hex)
    assert action(authority, full_state()).success

    def started(_):
        state = conversation.read()
        state['wizard_request'] = {'run_id': 'run-one', 'revision': 'revision-one'}
        conversation.write(state)
        WorkflowStatusService(authority.project_id).set_context({
            'wizard_request': {'run_id': 'run-one', 'revision': 'revision-one'},
            'agent_wizard_status': {'run_id': 'run-one', 'status': 'RUNNING', 'mode': 'full'},
        }, summary=True)
    assert execute(authority, 'start-fixture', Permission.GENERATE_PROPOSAL, {}, started).success
    assert not action(authority, full_state(2), revision=1).success
    saved = action(authority, full_state(2), revision=1, request_revision='revision-one')
    assert saved.success, saved.findings
    entry = execute(authority, 'resume', Permission.READ_MODEL, {}, wizard_intake.resume).data
    assert entry['resume']['phase'] == 'intake'
    assert conversation.snapshot(authority.project_id)['wizard_request']['revision'] == 'revision-one'


def test_completed_execution_does_not_reopen_old_intake():
    request = {'run_id': 'run', 'revision': 'revision'}
    assert wizard_intake.resume_summary(request, {'run_id': 'run', 'state': 'COMPLETED'}, {},
                                        {'status': 'STARTED'}) is None
    assert wizard_intake.resume_summary(request, {'run_id': 'run', 'state': 'RUNNING'}, {},
                                        {'status': 'STARTED'})['phase'] == 'execution'
