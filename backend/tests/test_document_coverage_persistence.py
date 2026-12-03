"""Coverage review remains project-bound editable intake, never an executed run."""
from copy import deepcopy
from uuid import uuid4
from backend.nis.agent.api.tool_contract import Permission
from backend.nis.agent.tools import conversation
from backend.nis.agent.tools.runtime import ToolAuthority, execute
from backend.nis.app import create_app
from backend.nis.workflow.services.service import WorkflowStatusService
from backend.tests.test_wizard_intake import full_state, action
from backend.tests.test_document_coverage_review import fixture, SOURCE

def test_coverage_review_survives_saved_intake_reload_without_start():
    authority = ToolAuthority('coverage-persist-' + uuid4().hex)
    envelope, analysis = fixture()
    envelope['project_id'] = authority.project_id
    group = analysis['coverage_groups'][0]
    state = full_state()
    state['taskText'] = SOURCE
    state['documentIntake'] = {'source': SOURCE, 'project': authority.project_id,
        'proposal': {'source_sha256': analysis['source_sha256'], 'quantity_analysis': analysis,
                     'interpretation': {'components': envelope['facts'], 'technologies': []}}}
    state['documentAnswers'] = {'source': SOURCE, 'project': authority.project_id,
        'values': {'q1': 'covered', 'coverage-group:q1': group['id']}}
    state['reviewedDocument'] = {'source': SOURCE, 'project': authority.project_id,
                                 'mode': 'full', 'equipment': envelope}
    saved = action(authority, state)
    assert saved.success, saved.findings
    result = create_app().test_client().get('/api/engineering/agent/wizard-intake?mode=full',
                                           headers={'X-Project-ID': authority.project_id})
    assert result.status_code == 200
    restored = result.json['data']['state']
    assert restored['documentIntake']['proposal']['quantity_analysis']['coverage_groups'] == analysis['coverage_groups']
    assert restored['documentAnswers'] == state['documentAnswers']
    assert restored['reviewedDocument']['equipment']['answers'] == envelope['answers']
    assert 'wizard_intake' not in conversation.snapshot(authority.project_id)
    workflow = execute(authority, 'workflow', Permission.READ_MODEL, {},
                       lambda _: WorkflowStatusService(authority.project_id).get(summary=True)).data
    assert not workflow['context'].get('wizard_request')
    assert workflow['artifact_checks']['engineering_model']['counts']['hardware_nodes'] == 0
