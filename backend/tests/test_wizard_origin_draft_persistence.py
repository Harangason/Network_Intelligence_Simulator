"""Wizard origin-edit persistence through the existing isolated API/service path."""
from copy import deepcopy
import json
from uuid import uuid4

import pytest
from backend.nis.agent.api.tool_contract import Permission
from backend.nis.agent.tools.runtime import ToolAuthority, execute
from backend.nis.agent.tools import conversation, project_draft, wizard_intake
from backend.nis.app import create_app
from backend.tests.test_wizard_intake import full_state, action


def origin_draft(project):
    proposal = {'communication': [{'id': 'message-1'}]}
    binding = json.dumps([project, 'design-1', 1, 'a' * 64, 'b' * 64, proposal],
                         ensure_ascii=False, separators=(',', ':'))
    return {'binding': binding, 'choices': {'message-1': {
        'action': 'CONFIRM_ADDITIONAL', 'sourceText': 'Wörtliche Quellenklärung',
        'sourceName': 'Anwenderklärung'}}}


@pytest.mark.parametrize('empty_draft', [{'binding': '', 'choices': {}},
                                       {'binding': '', 'choices': {}, 'invalid': True}])
def test_normal_api_persists_empty_origin_draft_before_wizard_navigation(empty_draft):
    app = create_app()
    client = app.test_client()
    project = 'origin-intake-' + uuid4().hex
    state = {**full_state(step=0), 'referenceOriginDraft': empty_draft}
    payload = {'mode': 'full', 'revision': 0, 'operation_id': uuid4().hex, 'state': state}
    headers = {'X-Project-ID': project}
    assert client.put('/api/engineering/agent/wizard-intake', json=payload, headers=headers).status_code == 403
    headers.update({'X-Review-CSRF': client.get('/api/engineering/agent/review-session').json['csrf_token'],
                    'X-Human-Review': 'confirmed'})
    first = client.put('/api/engineering/agent/wizard-intake', json=payload, headers=headers)
    assert first.status_code == 200, first.json
    assert first.json['data']['state'] == state
    repeated = client.put('/api/engineering/agent/wizard-intake', json=payload, headers=headers)
    assert repeated.status_code == 200 and repeated.json['data'] == first.json['data']
    # New application/client reads the committed project state, not browser cache.
    read = create_app().test_client().get('/api/engineering/agent/wizard-intake?mode=full',
                                          headers={'X-Project-ID': project})
    assert read.status_code == 200 and read.json['data']['state'] == state
    assert read.json['data']['revision'] == 1
    assert not execute(ToolAuthority(project), 'read', Permission.READ_MODEL, {},
                       lambda _: conversation.read()).data.get('wizard_request')


def test_origin_choices_roundtrip_and_stale_intake_revision_cannot_overwrite():
    authority = ToolAuthority('origin-review-' + uuid4().hex)
    state = {**full_state(), 'referenceOriginDraft': origin_draft(authority.project_id)}
    saved = action(authority, state)
    assert saved.success, saved.findings
    assert saved.data['state']['referenceOriginDraft'] == state['referenceOriginDraft']
    read = create_app().test_client().get('/api/engineering/agent/wizard-intake?mode=full',
                                          headers={'X-Project-ID': authority.project_id})
    assert read.json['data']['state']['referenceOriginDraft'] == state['referenceOriginDraft']
    changed = deepcopy(state)
    changed['referenceOriginDraft']['choices']['message-1']['action'] = 'DISCARD'
    assert not action(authority, changed, revision=0).success
    assert action(authority, changed, revision=1).success
    other = ToolAuthority('origin-review-other-' + uuid4().hex)
    assert execute(other, 'read', Permission.READ_MODEL, {}, wizard_intake.inspect).data is None
    # Persistence is editable input; it never creates server-side reference acceptance.
    stored = execute(authority, 'read', Permission.READ_MODEL, {}, lambda _: conversation.read()).data
    assert not stored.get('wizard_request') and not stored.get('engineering_draft')


@pytest.mark.parametrize('fault', ['project', 'unbound', 'foreign_id', 'action', 'extra_field',
                                   'invalid_flag', 'duplicate_binding_key', 'server_field'])
def test_invalid_origin_input_is_rejected_without_overwriting_saved_draft(fault):
    authority = ToolAuthority('origin-invalid-' + uuid4().hex)
    first = action(authority, full_state())
    assert first.success
    state = {**full_state(), 'referenceOriginDraft': origin_draft(authority.project_id)}
    draft = state['referenceOriginDraft']
    if fault == 'project': draft.update(origin_draft('another-project'))
    elif fault == 'unbound': draft['binding'] = ''
    elif fault == 'foreign_id': draft['choices']['not-in-proposal'] = draft['choices'].pop('message-1')
    elif fault == 'action': draft['choices']['message-1']['action'] = 'APPROVED'
    elif fault == 'extra_field': draft['choices']['message-1']['accepted'] = True
    elif fault == 'invalid_flag': draft['invalid'] = True
    elif fault == 'duplicate_binding_key':
        draft['binding'] = draft['binding'].replace('"communication":', '"communication":[],"communication":', 1)
    else: state['value_origin_review'] = {'accepted': True}
    assert not action(authority, state, revision=1).success
    persisted = execute(authority, 'read', Permission.READ_MODEL, {}, wizard_intake.inspect).data
    assert persisted['revision'] == 1 and persisted['state'] == full_state()


def test_stale_bound_edit_is_retained_as_untrusted_draft_not_review_authority():
    authority = ToolAuthority('origin-stale-' + uuid4().hex)
    state = {**full_state(), 'referenceOriginDraft': origin_draft(authority.project_id),
             'referenceDesign': {'project': authority.project_id, 'mode': 'full',
                                 'record': {'design_id': 'design-2', 'revision': 2}}}
    # The UI binding guard rejects reuse against a changed design. Autosave must
    # preserve the old edit so the user can see/review it, not silently approve it.
    saved = action(authority, state)
    assert saved.success, saved.findings
    assert saved.data['state']['referenceOriginDraft'] == state['referenceOriginDraft']
    stored = execute(authority, 'read', Permission.READ_MODEL, {}, lambda _: conversation.read()).data
    assert not stored.get('engineering_draft') and not stored.get('wizard_request')

    # The persisted client draft alone cannot manufacture a server-side approval.
    accepted = execute(authority, 'accept', Permission.GENERATE_PROPOSAL,
        {'design_id': 'design-1', 'revision': 1, 'request_sha256': 'b' * 64},
        project_draft.accept_reference_design)
    assert not accepted.success
    reread = execute(authority, 'read', Permission.READ_MODEL, {}, wizard_intake.inspect).data
    assert reread['state']['referenceOriginDraft'] == state['referenceOriginDraft']


@pytest.mark.parametrize('long_field', ['design_id', 'communication_id'])
def test_long_editable_ids_roundtrip_but_cannot_bypass_accept_domain_limit(long_field):
    authority = ToolAuthority('origin-long-' + uuid4().hex)
    design_id = 'd' * (81 if long_field == 'design_id' else 1)
    communication_id = 'm' * (121 if long_field == 'communication_id' else 1)
    proposal = {'communication': [{'id': communication_id}]}
    draft = {'binding': json.dumps([authority.project_id, design_id, 1, 'a' * 64, 'b' * 64, proposal]),
             'choices': {communication_id: {'action': 'DISCARD', 'sourceText': '', 'sourceName': ''}}}
    state = {**full_state(), 'referenceOriginDraft': draft}
    saved = action(authority, state)
    assert saved.success, saved.findings
    read = execute(authority, 'read', Permission.READ_MODEL, {}, wizard_intake.inspect).data
    assert read['state']['referenceOriginDraft'] == draft
    rejected = execute(authority, 'accept', Permission.GENERATE_PROPOSAL,
        {'design_id': design_id, 'revision': 1, 'request_sha256': 'b' * 64,
         'value_origin_decisions': [{'communication_id': communication_id, 'action': 'DISCARD'}]},
        project_draft.accept_reference_design)
    assert not rejected.success and rejected.status.value == 'INVALID_INPUT'
    assert any(long_field in finding['message'] for finding in rejected.findings)
    stored = execute(authority, 'read', Permission.READ_MODEL, {}, lambda _: conversation.read()).data
    assert not stored.get('engineering_draft') and not stored.get('wizard_request')
    assert execute(authority, 'read', Permission.READ_MODEL, {}, wizard_intake.inspect).data['state']['referenceOriginDraft'] == draft
