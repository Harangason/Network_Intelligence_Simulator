"""The emitted native grammar must agree with the unchanged identity decoder."""
from copy import deepcopy
import json

import httpx
from jsonschema import Draft202012Validator

from backend.tests.test_reference_communication_pagination import expanded_design
from backend.tests.test_reference_reasoner import (
    effective_reference_context,
    reasoner_with_transport,
    run_reference,
)


def test_native_schema_marks_previously_issued_extra_keys_readonly(monkeypatch):
    planner, prepared, _ = reasoner_with_transport(
        monkeypatch, design_factory=expanded_design
    )
    authored = planner.client._transport.handler
    observed = []

    def respond(request):
        response = authored(request)
        if request.url.path.endswith('/show'):
            return response
        payload = json.loads(request.content)
        if 'communication_by_id' not in payload['format'].get('properties', {}):
            return response
        context = effective_reference_context(payload['messages'])
        known = context['known_communication']
        occupied = [
            row['id'][len('extra:'):]
            for row in known if row['id'].startswith('extra:')
        ]
        value = json.loads(response.json()['message']['content'])
        validator = Draft202012Validator(payload['format'])
        validator.validate(value)
        new_values = [
            row for row in value['communication_by_id'].values()
            if row is not None
        ]
        if not occupied or not new_values:
            return response
        before = deepcopy(known)
        key = occupied[0]
        active = deepcopy(value)
        # Reuse an otherwise valid current sender/port/value. The sole defect
        # is reissuing an identity already owned by an accepted previous page.
        active['communication_by_id'] = {key: deepcopy(new_values[0])}
        assert not validator.is_valid(active), (
            'Native schema permits an active occupied extra key that the '
            'authoritative decoder necessarily rejects.'
        )
        reminder = deepcopy(value)
        reminder['communication_by_id'] = {key: None}
        validator.validate(reminder)
        # The property is optional; no known message must be re-emitted.
        empty = deepcopy(value)
        empty['communication_by_id'] = {}
        validator.validate(empty)
        # New free aliases remain available for genuine later request IDs.
        fresh = deepcopy(value)
        fresh['communication_by_id'] = {'future-poll-alias': deepcopy(new_values[0])}
        validator.validate(fresh)
        # Primary and private identities remain distinct, as before. Do not
        # prohibit a spelling solely because it resembles a canonical ID.
        primary_spelling = next(
            (identity for identity in context['communication_identity_slots']['all_primary'].values()
             if identity not in occupied), None
        )
        if primary_spelling:
            fresh['communication_by_id'] = {primary_spelling: deepcopy(new_values[0])}
            validator.validate(fresh)
        assert before == known
        observed.append(key)
        return response

    monkeypatch.setattr(planner.client._transport, 'handler', respond)
    result = run_reference(planner, prepared)
    assert observed
    rows = result['proposal']['communication']
    assert len(rows) == len({row['id'] for row in rows}) == 9
    assert result['source_evidence'] == prepared['source_evidence']
    assert result['canonical_writes'] is False
    assert result['approval_required'] is True

