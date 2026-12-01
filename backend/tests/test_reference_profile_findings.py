"""Mock-provider service regressions; no native-model or simulation PASS."""
from copy import deepcopy
import json

import httpx
import pytest

from backend.nis.agent.orchestration import project_intake as intake
from test_reference_reasoner import effective_reference_context, reasoner_with_transport, run_reference


def _with_open_finding(monkeypatch):
    reasoner, prepared, observed = reasoner_with_transport(monkeypatch)
    handler = reasoner.client._transport.handler
    injected = []
    injected_passes = set()
    finding = {'code': 'UNIT_PENDING_REVIEW', 'target_ref': 'source',
               'message': 'Diese Quellenentscheidung bleibt ausdrücklich offen.'}
    def respond(request):
        response = handler(request)
        if request.url.path.endswith('/show'):
            return response
        context = effective_reference_context(json.loads(request.content)['messages'])
        pass_kind = 'repair' if context.get('validation_feedback') else 'initial'
        if context['output_fields_for_this_stage'] == ['communication'] and pass_kind not in injected_passes:
            body = response.json()
            choice = json.loads(body['message']['content'])
            choice.setdefault('unresolved', []).append(deepcopy(finding))
            injected.append(deepcopy(finding))
            injected_passes.add(pass_kind)
            return httpx.Response(200, json={**body, 'message': {'content': json.dumps(choice)}})
        return response
    monkeypatch.setattr(reasoner.client._transport, 'handler', respond)
    return reasoner, prepared, observed, injected, finding


def test_valid_profile_with_open_finding_is_one_pass_and_remains_reviewable(monkeypatch):
    validator = intake.validate_reference_design_profile
    checked = []
    def validate(value, prepared, profile):
        checked.append(deepcopy(value))
        return validator(value, prepared, profile)
    monkeypatch.setattr(intake, 'validate_reference_design_profile', validate)
    reasoner, prepared, observed, injected, finding = _with_open_finding(monkeypatch)
    result = run_reference(reasoner, prepared)
    assert injected == [finding]
    assert len(checked) == 1
    assert finding in checked[0]['unresolved']
    assert finding in result['proposal']['unresolved']
    assert result['status'] == 'REVIEW_REQUIRED' and result['canonical_writes'] is False
    assert all(not row.get('validation_feedback') for row in observed)
    assert all(row['original_source'] == prepared['source_evidence']['source_text'] for row in observed)


def test_server_validation_failure_still_repairs_and_preserves_open_finding(monkeypatch):
    validator = intake.validate_reference_design_profile
    checked = []
    def validate(value, prepared, profile):
        checked.append(deepcopy(value))
        if len(checked) == 1:
            raise ValueError('Unitserverprofilfehler')
        return validator(value, prepared, profile)
    monkeypatch.setattr(intake, 'validate_reference_design_profile', validate)
    reasoner, prepared, observed, injected, finding = _with_open_finding(monkeypatch)
    # The mock authors the same finding once per actual profile attempt.
    result = run_reference(reasoner, prepared)
    assert len(checked) == 2 and injected == [finding, finding]
    assert any('Unitserverprofilfehler' in str(row.get('validation_feedback')) for row in observed)
    assert finding in result['proposal']['unresolved']
    assert result['status'] == 'REVIEW_REQUIRED' and result['canonical_writes'] is False


def test_persistent_server_profile_error_still_fails_after_three_attempts(monkeypatch):
    checked = []
    def reject(value, prepared, profile):
        checked.append(deepcopy(value))
        raise ValueError('Anhaltender Serverprofilfehler')
    monkeypatch.setattr(intake, 'validate_reference_design_profile', reject)
    reasoner, prepared, observed = reasoner_with_transport(monkeypatch)
    with pytest.raises(ValueError, match='Anhaltender Serverprofilfehler'):
        run_reference(reasoner, prepared)
    assert len(checked) == 3
    assert all(row['original_source'] == prepared['source_evidence']['source_text'] for row in observed)
