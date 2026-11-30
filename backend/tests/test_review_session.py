"""Stable review sessions preserve human intent across independent project writes."""
from uuid import uuid4
import json

import pytest

from backend.nis.app import create_app
from backend.tests.test_wizard_intake import full_state
from backend.nis.agent.api.tool_contract import Permission
from backend.nis.agent.tools import project_draft
from backend.nis.agent.tools.runtime import ToolAuthority, execute


SESSION = '/api/engineering/agent/review-session'
DRAFT = '/api/engineering/agent/project-draft'
INTAKE = '/api/engineering/agent/wizard-intake'
COOKIE = 'engineering_review_csrf'


def seed_draft(project):
    result = execute(ToolAuthority(project), 'create_review_fixture', Permission.GENERATE_PROPOSAL,
                     {'action': 'CREATE', 'operation_id': uuid4().hex,
                      'requirement': 'Ein neues Projekt mit drei Sensoren.'}, project_draft.command)
    assert result.success, result.findings
    return result.data['draft']


@pytest.mark.parametrize('order', [('amend', 'intake'), ('intake', 'amend')])
def test_review_reacquisition_preserves_both_independent_human_actions(order):
    project = 'review-parallel-' + uuid4().hex
    seed_draft(project)
    client = create_app().test_client()
    first = client.get(SESSION)
    second = client.get(SESSION)
    assert first.status_code == second.status_code == 200
    assert first.json['csrf_token'] == second.json['csrf_token']
    tokens = {'amend': first.json['csrf_token'], 'intake': second.json['csrf_token']}
    operation = uuid4().hex
    payloads = {
        'amend': {'action': 'AMEND', 'operation_id': operation, 'revision': 1,
                  'requirement': 'Ergänze einen Raspberry Pi.'},
        'intake': {'mode': 'full', 'revision': 0, 'operation_id': uuid4().hex,
                   'state': {**full_state(0), 'taskText': 'Ein neues Projekt mit drei Sensoren.'}},
    }
    responses = {}
    for action in order:
        headers = {'X-Project-ID': project, 'X-Human-Review': 'confirmed',
                   'X-Review-CSRF': tokens[action]}
        method, path = (client.post, DRAFT) if action == 'amend' else (client.put, INTAKE)
        responses[action] = method(path, json=payloads[action], headers=headers)
        assert responses[action].status_code == 200, action + ': ' + json.dumps(responses[action].json, ensure_ascii=False)
    saved = client.get(DRAFT, headers={'X-Project-ID': project}).json['data']
    assert saved['revision'] == 2
    assert saved['original_requirement'] == 'Ein neues Projekt mit drei Sensoren.'
    assert sorted(x['name'] for x in saved['devices']) == ['RaspberryPi', 'Sensor1', 'Sensor2', 'Sensor3']
    # Repeated explicit operation remains idempotent; reacquiring a token must not duplicate a controller.
    repeated = client.post(DRAFT, json=payloads['amend'], headers={
        'X-Project-ID': project, 'X-Human-Review': 'confirmed',
        'X-Review-CSRF': client.get(SESSION).json['csrf_token']})
    assert repeated.status_code == 200 and repeated.json['data'] == responses['amend'].json['data']
    assert client.get(INTAKE + '?mode=full', headers={'X-Project-ID': project}).json['data']['state'] == payloads['intake']['state']


@pytest.mark.parametrize('rejection', ['missing_cookie', 'other_browser', 'wrong_token', 'missing_human', 'foreign_origin'])
def test_reused_session_never_weakens_human_or_csrf_rejection(rejection):
    project = 'review-rejected-' + uuid4().hex
    seed_draft(project)
    app = create_app()
    client = app.test_client()
    token = client.get(SESSION).json['csrf_token']
    assert client.get(SESSION).json['csrf_token'] == token
    headers = {'X-Project-ID': project, 'X-Human-Review': 'confirmed', 'X-Review-CSRF': token}
    if rejection == 'missing_cookie':
        client = app.test_client()
    elif rejection == 'other_browser':
        headers['X-Review-CSRF'] = app.test_client().get(SESSION).json['csrf_token']
        assert headers['X-Review-CSRF'] != token
    elif rejection == 'wrong_token':
        headers['X-Review-CSRF'] = token + '-invalid'
    elif rejection == 'missing_human':
        headers.pop('X-Human-Review')
    else:
        headers['Origin'] = 'https://untrusted.invalid'
    result = client.post(DRAFT, json={'action': 'AMEND', 'operation_id': uuid4().hex,
                                     'revision': 1, 'requirement': 'Ergänze einen Raspberry Pi.'}, headers=headers)
    assert result.status_code == 403
    saved = app.test_client().get(DRAFT, headers={'X-Project-ID': project}).json['data']
    assert saved['revision'] == 1 and len(saved['devices']) == 3
    assert all(x['role'] == 'SENSOR' for x in saved['devices'])


def test_session_cookie_constraints_and_no_store_remain_intact():
    client = create_app().test_client()
    first = client.get(SESSION, base_url='https://localhost')
    second = client.get(SESSION, base_url='https://localhost')
    assert first.json['csrf_token'] == second.json['csrf_token']
    assert len(first.json['csrf_token']) == 43
    for response in (first, second):
        cookie = response.headers['Set-Cookie']
        assert 'HttpOnly' in cookie and 'SameSite=Strict' in cookie and 'Secure' in cookie
        assert 'Path=/api/engineering/agent' in cookie and 'Max-Age=1800' in cookie
        assert response.headers['Cache-Control'] == 'no-store'


@pytest.mark.parametrize('malformed', ['', 'not-a-session', 'x' * 44, '!' * 43])
def test_malformed_cookie_does_not_become_the_shared_session(malformed):
    client = create_app().test_client()
    client.set_cookie(COOKIE, malformed, path='/api/engineering/agent')
    result = client.get(SESSION)
    assert result.status_code == 200
    assert len(result.json['csrf_token']) == 43
    assert result.json['csrf_token'] != malformed
    assert client.get(SESSION).json['csrf_token'] == result.json['csrf_token']


def test_partial_nonempty_initial_state_remains_invalid_after_session_reacquisition():
    client = create_app().test_client()
    token = client.get(SESSION).json['csrf_token']
    assert client.get(SESSION).json['csrf_token'] == token
    response = client.put(INTAKE, json={'mode': 'full', 'revision': 0,
        'operation_id': uuid4().hex, 'state': {'taskText': 'Drei Sensoren', 'taskFiles': [], 'step': 0}},
        headers={'X-Project-ID': 'review-invalid-' + uuid4().hex,
                 'X-Human-Review': 'confirmed', 'X-Review-CSRF': token})
    assert response.status_code == 409 and response.json['status'] == 'INVALID_INPUT'
