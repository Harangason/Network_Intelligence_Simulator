"""Actual SQL review of separately sourced channels, no native or simulation proof."""
from copy import deepcopy
from hashlib import sha256
from uuid import uuid4
import pytest
from backend.nis.agent.orchestration import project_intake as intake
from backend.nis.agent.orchestration.local_reasoner import LocalEngineeringReasoner
from backend.nis.agent.tools import project_draft as drafts
from backend.nis.agent.tools.runtime import ToolAuthority
from backend.tests.test_reference_design import fixture_request
from backend.tests.test_reference_reasoner import complete_design
from backend.tests.test_reference_value_origin_service import call, marker


@pytest.fixture
def many_channels(monkeypatch):
    async def unit_plan(_self, prepared):
        proposal = complete_design(prepared)
        request = next(row for row in proposal['communication'] if row['id'] == 'request')
        for index in range(16):
            proposal['communication'].append({**deepcopy(request), 'id':f'additional-{index}',
                'signal_name':f'Additional reviewed feedback {index}',
                'rationale':f'Authored independent test feedback {index}, not a physical evidence claim.'})
        return intake.validate_reference_design(proposal, prepared)
    monkeypatch.setattr(LocalEngineeringReasoner, 'plan_reference_design', unit_plan)
    authority = ToolAuthority('review-cardinality-' + uuid4().hex, 'test-human')
    request = {**fixture_request(), 'source_request_id':uuid4().hex}
    generated = call(authority, drafts.generate_reference_design, request)
    assert generated.success, generated.findings
    record = generated.data
    unknown = [row['target_ref'] for row in record['proposal']['unresolved']
               if row['code'] == 'REFERENCE_VALUE_ORIGIN_UNKNOWN']
    assert len(unknown) == 17 and len(set(unknown)) == 17
    arguments = {key:record[key] for key in ['design_id','revision','request_sha256']}
    arguments.update(value_origin_decisions=[],value_origin_sources=[])
    for index, identity in enumerate(unknown):
        text = f'The test operator separately confirms feedback channel {index}, its shown sender, recipient and encoding.'
        source = {'id':f'channel-source-{index}','name':f'Literal clarification {index}',
            'role':'USER_CLARIFICATION','text':text,'source_sha256':sha256(text.encode()).hexdigest(),
            'allowed_fields':['communication']}
        arguments['value_origin_sources'].append(source)
        arguments['value_origin_decisions'].append({'communication_id':identity,'action':'CONFIRM_ADDITIONAL',
            'reference_source_id':source['id'],'source_quote':text})
    return authority, request, record, arguments


def test_seventeen_separate_channel_clarifications_accept_atomically_and_survive_reload(many_channels):
    authority, request, original, arguments = many_channels
    accepted = call(authority, drafts.accept_reference_design, arguments)
    assert accepted.success, accepted.findings
    record = accepted.data
    assert record['status'] == 'ACCEPTED'
    assert record['revision'] == original['revision'] + 1
    assert record['proposal']['unresolved'] == []
    assert record['value_origin_review']['review_sources'] == arguments['value_origin_sources']
    entries = record['value_origin_review']['entries']
    assert len(entries) == 17
    assert {row['identity_payload']['reference_source_id'] for row in entries} == {
        row['id'] for row in arguments['value_origin_sources']}
    saved = call(authority, lambda _: drafts.inspect_reference_design())
    assert saved.success and saved.data == record
    assert call(authority, drafts.accept_reference_design, arguments).data == record
    prompt = request['prompt'] + '\n' + marker(record)
    revalidated = call(authority, lambda _: drafts.reference_design_for_prompt(prompt))
    assert revalidated.success, revalidated.findings
    assert revalidated.data['value_origin_review'] == record['value_origin_review']


def test_seventeenth_clarification_still_checks_literal_hash_and_rolls_back(many_channels):
    authority, _request, original, arguments = many_channels
    altered = deepcopy(arguments)
    altered['value_origin_sources'][-1]['source_sha256'] = '0' * 64
    rejected = call(authority, drafts.accept_reference_design, altered)
    assert not rejected.success
    # Capacity must not mask this negative test as a list-length rejection.
    assert 'Zusatzkanal' in str(rejected.findings)
    saved = call(authority, lambda _: drafts.inspect_reference_design())
    assert saved.success and saved.data == original
