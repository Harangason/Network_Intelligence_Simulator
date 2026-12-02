"""Mock-provider stage checks, not native inference or release evidence."""
from copy import deepcopy
import json

import httpx
import pytest
from backend.nis.agent.orchestration import project_intake as intake
from backend.tests.test_reference_reasoner import (
    reasoner_with_transport, run_reference, effective_reference_context,
    native_communication_rows, replace_native_communication_rows, complete_design,
    test_reference_profile_replan_discards_stale_downstream_stage_outputs as existing_forwardref_final_check,
)


def _mismatch_transport(monkeypatch, role, persistent=False):
    captured=[]
    reasoner, prepared, observed=reasoner_with_transport(monkeypatch, capture=captured)
    handler=reasoner.client._transport.handler
    changed=[]
    def respond(request):
        response=handler(request)
        if request.url.path.endswith('/show'):
            return response
        context=effective_reference_context(json.loads(request.content)['messages'])
        if context['output_fields_for_this_stage'] != ['communication']:
            return response
        if changed and not persistent:
            return response
        body=response.json(); choice=json.loads(body['message']['content'])
        native_communication_rows_with_change=native_communication_rows(choice)
        row=next((x for x in native_communication_rows_with_change if x['role']==role),None)
        if row is None:
            return response
        if role=='MEASUREMENT':
            other=next(item for item in prepared['catalog']['measurements'] if item['id']=='humidity')
            row['encoding']['unit']=other['unit']
            if 'payloadBytes' in other:
                row['encoding']['length_bits']=other['payloadBytes'] * 8
        else:
            # Reuse an independently valid numeric measurement wire, which is incompatible with the selected boolean actuator command.
            row['encoding']=deepcopy(complete_design(prepared)['communication'][0]['encoding'])
        # The injected wire must pass canonical standalone checks; only its selected device binding is wrong.
        intake._validate_reference_wire(intake.ReferenceWireDefinition.model_validate(row['encoding']).model_dump(mode='json'))
        actual_id = (context['communication_identity_slots']['primary'][row['producer_device_id']]
                     if row['id'].startswith('__primary__') else row['id'])
        replace_native_communication_rows(choice, native_communication_rows_with_change)
        changed.append({'id':actual_id,'producer':row['producer_device_id']})
        return httpx.Response(200,json={**body,'message':{'content':json.dumps(choice)}})
    monkeypatch.setattr(reasoner.client._transport,'handler',respond)
    return reasoner,prepared,observed,captured,changed


@pytest.mark.parametrize('role',['MEASUREMENT','COMMAND'])
def test_wrong_selected_binding_retries_same_page_without_replanning(monkeypatch,role):
    reasoner,prepared,observed,captured,changed=_mismatch_transport(monkeypatch,role)
    result=run_reference(reasoner,prepared)
    assert len(changed)==1
    assert sum(row['inventory_target_for_this_stage'] is not None for row in observed)==2
    assert all(row['original_source']==prepared['source_evidence']['source_text'] for row in observed)
    rejected=[call for call in result['model_calls'] if call.get('validation_status')=='REJECTED']
    assert len(rejected)==1 and changed[0]['id'] in rejected[0]['validation_error']
    assert changed[0]['producer'] in rejected[0]['validation_error']
    assert any(call.get('validation_status')=='VALIDATED' and call.get('stage')=='Fachliche Kommunikation' for call in result['model_calls'])
    assert result['status']=='REVIEW_REQUIRED' and result['canonical_writes'] is False
    messages=result['proposal']['communication']
    assert any(row['transmission_mode']=='ON_REQUEST' and any(other['id']==row['request_communication_id'] for other in messages) for row in messages)


def test_persistent_mismatched_measurement_fails_without_whole_profile_retry(monkeypatch):
    reasoner,prepared,observed,captured,changed=_mismatch_transport(monkeypatch,'MEASUREMENT',persistent=True)
    with pytest.raises(ValueError,match='Kommunikationskodierung passt nicht zur gewählten Messgröße'):
        run_reference(reasoner,prepared)
    assert len(changed)==2
    assert sum(row['inventory_target_for_this_stage'] is not None for row in observed)==2
    assert changed[0]==changed[1]
    assert all(row['original_source']==prepared['source_evidence']['source_text'] for row in observed)


def test_forward_request_reference_remains_final_profile_check(monkeypatch,caplog):
    # Existing real final validator regression; the later page must not be
    # rejected early solely because its forward request is not known yet.
    existing_forwardref_final_check(monkeypatch,caplog)
