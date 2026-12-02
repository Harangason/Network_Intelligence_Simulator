"""Isolated source/draft/review regressions; not native Qwen or E2E proof."""
from copy import deepcopy
import json
from uuid import uuid4

import pytest

from backend.nis.agent.api.tool_contract import Permission
from backend.nis.agent.tools.runtime import ToolAuthority, execute
from backend.nis.agent.tools import project_draft as drafts
from backend.nis.agent.orchestration import project_intake as intake
from backend.nis.agent.orchestration.local_reasoner import LocalEngineeringReasoner
from backend.tests.test_reference_design import fixture_request, fixture_design


def marker(record):
    return drafts.REFERENCE_DESIGN_MARKER + json.dumps({key: record[key] for key in (
        'schema_version', 'design_id', 'revision', 'request_sha256', 'source_sha256',
        'status', 'proposal', 'fact_id_map', 'decision_evidence', 'protected_fields', 'value_origin_review')}, ensure_ascii=False)


def reviewable_source_fixture(prepared):
    """Explicit positive scenario: primary temperature and cyclic owned actuator command.

    This revision/isolation fixture does not test a bus request exchange or an
    invented feedback channel. Those have their own positive/negative tests.
    """
    from backend.tests.test_reference_reasoner import complete_design
    value = complete_design(prepared)
    value['communication'] = [row for row in value['communication'] if row['role'] in {'MEASUREMENT','COMMAND'}]
    for row in value['communication']:
        if row['role']=='COMMAND':
            row.update(transmission_mode='CYCLIC',request_source=None,request_communication_id=None,
                       min_interval_ms=None,response_processing_ms=None)
    return value


@pytest.fixture(params=['EXAMPLE_PROJECT', 'REAL_PROJECT'])
def reference(monkeypatch, request):
    mode = request.param
    calls = []
    async def unit_inference(_self, prepared):
        calls.append(prepared['request_sha256'])
        return intake.validate_reference_design(reviewable_source_fixture(prepared), prepared)
    monkeypatch.setattr(LocalEngineeringReasoner, 'plan_reference_design', unit_inference)
    authority = ToolAuthority('reference-draft-' + uuid4().hex, 'local-human')
    request = {**fixture_request(), 'mode': mode, 'source_request_id': uuid4().hex}
    result = execute(authority, 'reference-plan', Permission.GENERATE_PROPOSAL, request, drafts.generate_reference_design)
    assert result.success, result.findings
    return authority, request, result.data, calls


def run(authority, handler, arguments=None):
    result = execute(authority, handler.__name__, Permission.GENERATE_PROPOSAL, arguments or {}, handler)
    return result


def test_canceled_reference_generation_persists_terminal_state_and_allows_normal_retry(monkeypatch):
    import asyncio
    async def canceled(_self, prepared):
        raise asyncio.CancelledError()
    authority = ToolAuthority('reference-canceled-' + uuid4().hex, 'local-human')
    request = {**fixture_request(), 'source_request_id': uuid4().hex}
    monkeypatch.setattr(LocalEngineeringReasoner, 'plan_reference_design', canceled)
    result = run(authority, drafts.generate_reference_design, request)
    assert not result.success and result.status.value == 'BLOCKED'
    assert result.findings[0]['code'] == 'DOCUMENT_REQUEST_CANCELED'
    current = execute(authority, 'inspect', Permission.READ_MODEL, {}, lambda _: drafts.inspect()).data
    assert current['reference_generation']['status'] == 'CANCELED'
    assert current['status'] == 'REFERENCE_CANCELED' and not current.get('reference_design')
    from backend.nis.agent.tools import model
    assert execute(authority, 'objects', Permission.READ_MODEL, {}, lambda _: model.objects('HardwareNode')).data == []
    async def complete(_self, prepared):
        return intake.validate_reference_design(fixture_design(prepared), prepared)
    monkeypatch.setattr(LocalEngineeringReasoner, 'plan_reference_design', complete)
    retried = run(authority, drafts.generate_reference_design, request)
    assert retried.success and retried.data['status'] == 'REVIEW_REQUIRED'


def test_late_reference_cancellation_cannot_overwrite_successor_token(monkeypatch):
    import asyncio
    from backend.nis.agent.tools import conversation
    async def superseded(_self, prepared):
        state = conversation.read()
        state['engineering_draft']['reference_generation'].update(token='new-owner', status='RUNNING')
        conversation.write(state)
        raise asyncio.CancelledError()
    authority = ToolAuthority('reference-successor-' + uuid4().hex, 'local-human')
    monkeypatch.setattr(LocalEngineeringReasoner, 'plan_reference_design', superseded)
    result = run(authority, drafts.generate_reference_design, {**fixture_request(), 'source_request_id': uuid4().hex})
    assert not result.success
    current = execute(authority, 'inspect', Permission.READ_MODEL, {}, lambda _: drafts.inspect()).data
    assert current['reference_generation']['token'] == 'new-owner'
    assert current['reference_generation']['status'] == 'RUNNING'


def test_reference_retry_recovers_running_state_after_worker_disappears(monkeypatch):
    import asyncio
    from backend.nis.agent.tools import conversation
    from backend.nis.infrastructure.persistence.db import get_pool

    authority = ToolAuthority('reference-restart-' + uuid4().hex, 'local-human')
    request = {**fixture_request(), 'source_request_id': uuid4().hex}

    async def canceled(_self, prepared):
        raise asyncio.CancelledError()

    monkeypatch.setattr(LocalEngineeringReasoner, 'plan_reference_design', canceled)
    assert not run(authority, drafts.generate_reference_design, request).success

    def restore_abandoned_status(_):
        state = conversation.read()
        state['engineering_draft']['reference_generation']['status'] = 'RUNNING'
        conversation.write(state)
        return {}

    assert run(authority, restore_abandoned_status).success

    async def complete(_self, prepared):
        return intake.validate_reference_design(fixture_design(prepared), prepared)

    monkeypatch.setattr(LocalEngineeringReasoner, 'plan_reference_design', complete)
    lock_name = f'nis:wizard-reference:{authority.project_id}'
    with get_pool().connection() as conn:
        conn.execute('SELECT pg_advisory_lock(hashtextextended(%s, 0))', (lock_name,))
        try:
            assert run(authority, drafts.generate_reference_design, request).status.value == 'CONFLICT'
        finally:
            conn.execute('SELECT pg_advisory_unlock(hashtextextended(%s, 0))', (lock_name,))
    retried = run(authority, drafts.generate_reference_design, request)
    assert retried.success and retried.data['status'] == 'REVIEW_REQUIRED'


def test_reference_reply_checkpoint_is_only_replayed_for_same_project_and_input(monkeypatch, tmp_path):
    from backend.nis.agent.orchestration.local_reasoner import ReferenceReplyCheckpoints
    from backend.nis.infrastructure.storage.saved_storage import ProjectArtifactStore

    monkeypatch.setenv('SIMULATOR_SAVED_ROOT', str(tmp_path))
    store = ProjectArtifactStore('source-project')
    binding = {'source': 's1', 'model': 'm1'}
    first = ReferenceReplyCheckpoints(store, binding)
    payload = {'messages': [{'role': 'user', 'content': 'source'}]}
    reply = {'message': {'content': '{}'}, 'done_reason': 'stop'}
    first.save(first.path_for(payload), reply)
    restarted = ReferenceReplyCheckpoints(store, binding)
    assert restarted.read(restarted.path_for(payload)) == reply
    assert restarted.read(restarted.path_for({**payload, 'format': {}})) is None
    wrong_source = ReferenceReplyCheckpoints(store, {**binding, 'source': 's2'})
    assert wrong_source.read(wrong_source.path_for(payload)) is None
    other = ReferenceReplyCheckpoints(ProjectArtifactStore('other-project'), binding)
    assert other.read(other.path_for(payload)) is None
    store.path(first.path_for(payload)).write_text('{"reply":{}}', encoding='utf-8')
    assert restarted.read(restarted.path_for(payload)) is None


def test_native_draft_planning_persists_complete_source_and_replays_same_operation(reference):
    authority, request, record, calls = reference
    assert record['status'] == 'REVIEW_REQUIRED' and record['canonical_writes'] is False
    assert record['request']['prompt'] == request['prompt']
    repeated = run(authority, drafts.generate_reference_design, request)
    assert repeated.success and repeated.data == record
    reconnect = run(authority, drafts.generate_reference_design, {**request, 'source_request_id': uuid4().hex})
    assert reconnect.success and reconnect.data == record
    assert calls == [record['request_sha256']]
    current = execute(authority, 'read', Permission.READ_MODEL, {}, lambda _: drafts.inspect()).data
    assert current['source_format'] == 'REFERENCE_DOCUMENT'
    assert current['mode'] == record['mode'] == request['mode']
    assert current['sources'][0]['text'] == record['source_evidence']['source_text']
    from backend.nis.agent.tools import model
    assert execute(authority, 'objects', Permission.READ_MODEL, {}, lambda _: model.objects('HardwareNode')).data == []


def test_same_reference_operation_cannot_change_source(reference):
    authority, request, record, calls = reference
    changed = {**request, 'reference_sources': [{'id': 'extra', 'name': 'design', 'role': 'USER_CLARIFICATION',
        'text': 'Beispiel', 'source_sha256': __import__('hashlib').sha256(b'Beispiel').hexdigest(), 'allowed_fields': ['ports']}]}
    rejected = run(authority, drafts.generate_reference_design, changed)
    assert not rejected.success
    assert calls == [record['request_sha256']]


def test_reference_review_is_bound_to_project_and_revision(reference):
    authority, _request, record, _calls = reference
    args = {key: record[key] for key in ('design_id', 'revision', 'request_sha256')}
    assert not run(ToolAuthority('other-' + uuid4().hex), drafts.accept_reference_design, args).success
    assert not run(authority, drafts.accept_reference_design, {**args, 'revision': record['revision'] + 3}).success
    accepted = run(authority, drafts.accept_reference_design, args)
    assert accepted.success, accepted.findings
    assert accepted.data['status'] == 'ACCEPTED'
    assert run(authority, drafts.accept_reference_design, args).data == accepted.data
    assert accepted.data['canonical_writes'] is False


def test_client_cannot_relabel_or_replace_reference_decisions(reference):
    authority, request, record, _calls = reference
    accepted = run(authority, drafts.accept_reference_design, {key: record[key] for key in ('design_id', 'revision', 'request_sha256')}).data
    for field, value in [('proposal', {}), ('decision_evidence', []), ('protected_fields', {'commands': {}})]:
        altered = deepcopy(accepted)
        altered[field] = value
        if altered[field] == accepted[field]:
            continue
        prompt = request['prompt'] + '\n' + marker(altered)
        result = run(authority, lambda _: drafts.reference_design_for_prompt(prompt))
        assert not result.success, field


def test_literal_inventory_parser_cannot_replace_rich_document_draft(reference):
    authority, _request, record, _calls = reference
    current = execute(authority, 'read', Permission.READ_MODEL, {}, lambda _: drafts.inspect()).data
    result = run(authority, drafts.command, {'action': 'AMEND', 'operation_id': uuid4().hex,
                                           'revision': current['revision'], 'requirement': 'Ein Sensor'})
    assert not result.success
    assert execute(authority, 'read', Permission.READ_MODEL, {}, lambda _: drafts.inspect()).data == current


def test_accepted_source_plan_survives_normal_wizard_capture(reference):
    authority, request, record, _calls = reference
    accepted = run(authority, drafts.accept_reference_design, {key: record[key] for key in ('design_id', 'revision', 'request_sha256')}).data
    prompt = request['prompt'] + '\n' + marker(accepted)
    def capture(_):
        from backend.nis.agent.tools import conversation, structured_project_draft
        state = conversation.read()
        structured_project_draft.capture(state, {'run_id': 'test-run', 'revision': 1, 'prompt': prompt, 'target': 'simulation'},
                                         {'industry': 'embedded_systems', 'technologies': ['CAN'], 'task': 'full original'})
        conversation.write(state)
        return drafts.reference_design_for_prompt(prompt)
    result = run(authority, capture)
    assert result.success, result.findings
    assert result.data == accepted


def test_reference_acceptance_is_not_an_agent_approval_tool():
    from backend.nis.agent.tools.services import TOOLS
    assert 'generate_reference_design' in TOOLS
    assert 'inspect_reference_design' in TOOLS
    assert 'accept_reference_design' not in TOOLS



def test_accepted_plan_cannot_bypass_new_validation_findings(reference, monkeypatch):
    authority, request, record, _calls = reference
    accepted = run(authority, drafts.accept_reference_design,
                   {key: record[key] for key in ('design_id', 'revision', 'request_sha256')}).data
    original = intake.validate_reference_design
    def newly_required(proposal, prepared, **kwargs):
        checked = original(proposal, prepared, **kwargs)
        checked['proposal']['unresolved'].append({'code': 'NEW_REQUIRED_CONFIGURATION',
            'target_ref': 'PC', 'message': 'New mandatory configuration remains unresolved'})
        return checked
    monkeypatch.setattr(intake, 'validate_reference_design', newly_required)
    result = run(authority, lambda _: drafts.reference_design_for_prompt(request['prompt'] + '\n' + marker(accepted)))
    assert not result.success
    assert any('aktuellen Entwurfsanforderungen' in row['message'] for row in result.findings)
