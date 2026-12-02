"""Private primary slot and owner authority tests; no model or simulation evidence."""
from copy import deepcopy
import pytest
from backend.nis.agent.orchestration import local_reasoner as reasoner, project_intake as intake


def page(slots, choices=None, complete=True):
    return {'communication':[], 'communication_choices':choices or [], 'communication_complete':complete,
            'primary_measurement_slots':slots}


def test_primary_slot_binds_id_role_and_origin_and_preserves_authored_fields():
    data = page({'sensor-a':{'id':'msg-a','source_port_id':'port-a','encoding':{'unit':'degC'}}})
    assert reasoner._reference_expand_communication_page(data, {'sensor-a':'measurement:origin'}) is True
    row = data['communication'][0]
    assert row == {'id':'msg-a','source_port_id':'port-a','encoding':{'unit':'degC'},
                   'producer_device_id':'sensor-a','role':'MEASUREMENT','value_origin_ref':'measurement:origin'}


@pytest.mark.parametrize('bad', [{}, {'other':{}}, {'sensor-a':{'producer_device_id':'other'}},
                                  {'sensor-a':{'role':'FEEDBACK'}}, {'sensor-a':{'value_origin_ref':None}}])
def test_primary_slot_rejects_missing_foreign_or_authored_server_identity(bad):
    with pytest.raises(ValueError):
        reasoner._reference_expand_communication_page(page(bad), {'sensor-a':'measurement:origin'})


def test_primary_slots_count_against_same_page_limit():
    with pytest.raises(ValueError):
        reasoner._reference_expand_communication_page(page({'sensor-a':{}}, choices=[{}]*4), {'sensor-a':'measurement:origin'})
    data = {'communication':[], 'communication_choices':[], 'communication_complete':True}
    assert reasoner._reference_expand_communication_page(data, {}) is True


def test_actuator_command_origin_only_offered_to_its_confirmed_owner():
    devices={'sensor':{'id':'sensor','name':'Sensor','kind':'SENSOR'},
             'owner':{'id':'owner','name':'Owner','kind':'CONTROLLER'},
             'other':{'id':'other','name':'Other','kind':'CONTROLLER'},
             'actuator':{'id':'actuator','name':'Actuator','kind':'ACTUATOR','owner_device_id':'owner'}}
    commands=[{'device_id':'actuator','definition':{'unit':'code'}}]
    common={'project_id':'project','source_sha256':'a'*64,'request_sha256':'b'*64}
    def candidates(producer):
        return intake.reference_existing_nonmeasurement_origins(producer, devices, commands, [], {}, **common)
    assert any(value['kind']=='COMMAND' for value in candidates('owner').values())
    assert not any(value['kind']=='COMMAND' for value in candidates('sensor').values())
    assert not any(value['kind']=='COMMAND' for value in candidates('other').values())


def test_selected_primary_slots_are_per_sensor_skip_prior_page_and_missing_port():
    prepared={'project_id':'p','source_sha256':'a'*64,'request_sha256':'b'*64,
              'catalog':{'measurements':[{'id':'one','unit':'u'},{'id':'two','unit':'v'}]}}
    current={'devices':[{'id':'a','name':'A','kind':'SENSOR'}, {'id':'b','name':'B','kind':'SENSOR'}],
             'measurements':[{'device_id':'a','measurement_id':'one'},{'device_id':'b','measurement_id':'two'}],
             'ports':[{'id':'pa','device_id':'a'},{'id':'pb','device_id':'b'}], 'communication':[]}
    selected=reasoner._reference_primary_slot_bindings(prepared,current,['a','b'])
    assert set(selected)=={'a','b'} and selected['a'] != selected['b']
    current['communication']=[{'producer_device_id':'a','value_origin_ref':selected['a']}]
    assert reasoner._reference_primary_slot_bindings(prepared,current,['a','b']) == {'b':selected['b']}
    current['ports']=[{'id':'pa','device_id':'a'}]
    assert reasoner._reference_primary_slot_bindings(prepared,current,['a','b']) == {}


def test_planning_contract_revision_invalidates_request_but_keeps_original_source(monkeypatch):
    from backend.nis.agent.orchestration import project_intake as intake
    from backend.tests.test_reference_design import fixture_request
    request = fixture_request()
    previous = intake.prepare_reference_design(request)
    monkeypatch.setattr(intake, 'REFERENCE_PLANNING_CONTRACT_REVISION',
                        intake.REFERENCE_PLANNING_CONTRACT_REVISION + '-future')
    updated = intake.prepare_reference_design(request)
    assert updated['source_sha256'] == previous['source_sha256']
    assert updated['catalog_sha256'] != previous['catalog_sha256']
    assert updated['request_sha256'] != previous['request_sha256']
    with pytest.raises(ValueError, match='veralteten Auftragsrevision'):
        intake.validate_reference_design({}, previous)


def test_explicit_primary_review_clears_only_proven_derived_findings():
    from backend.nis.agent.orchestration import project_intake as intake
    from backend.tests.test_reference_design import fixture_request
    from backend.tests.test_reference_reasoner import complete_design
    prepared = intake.prepare_reference_design(fixture_request())
    proposal = intake.ReferenceDesignProposal.model_validate(complete_design(prepared)).model_dump(mode='json')
    row = next(item for item in proposal['communication'] if item['role'] == 'MEASUREMENT')
    row['role'] = 'FEEDBACK'; row['value_origin_ref'] = None
    first = intake.validate_reference_design(proposal, prepared)['proposal']
    sensor, message = row['producer_device_id'], row['id']
    assert any(item['code']=='REFERENCE_VALUE_ORIGIN_UNKNOWN' and item['target_ref']==message for item in first['unresolved'])
    assert any(item['code']=='REFERENCE_PRIMARY_MEASUREMENT_UNPLANNED' and item['target_ref']==sensor for item in first['unresolved'])
    unrelated = {'code':'OTHER_REVIEW','target_ref':sensor,'message':'Andere echte Entscheidung bleibt offen.'}
    first['unresolved'].append(unrelated)
    binding = {'project_id':prepared['project_id'],'design_id':'review-design','revision':1,
        'source_sha256':prepared['source_sha256'],'request_sha256':prepared['request_sha256'],
        'proposal_sha256':intake._reference_digest(first)}
    prepared['value_origin_binding'] = binding
    fixed, receipt = intake.reference_value_origin_review(prepared, first,
        [{'communication_id':message,'action':'PRIMARY_MEASUREMENT'}], [], binding)
    assert not any(item['code']=='REFERENCE_VALUE_ORIGIN_UNKNOWN' and item['target_ref']==message for item in fixed['unresolved'])
    assert not any(item['code']=='REFERENCE_PRIMARY_MEASUREMENT_UNPLANNED' and item['target_ref']==sensor for item in fixed['unresolved'])
    assert unrelated in fixed['unresolved']
    checked = intake.validate_reference_design(fixed, prepared, value_origin_review=receipt)
    assert unrelated in checked['proposal']['unresolved']
    assert intake._reference_digest(checked['proposal']) == receipt['accepted_proposal_sha256']
    wrong = deepcopy(first)
    next(item for item in wrong['communication'] if item['id']==message)['encoding']['unit'] = '__wrong_unit__'
    wrong_binding = {**binding,'proposal_sha256':intake._reference_digest(wrong)}
    prepared['value_origin_binding'] = wrong_binding
    with pytest.raises(ValueError):
        intake.reference_value_origin_review(prepared, wrong,
            [{'communication_id':message,'action':'PRIMARY_MEASUREMENT'}], [], wrong_binding)
