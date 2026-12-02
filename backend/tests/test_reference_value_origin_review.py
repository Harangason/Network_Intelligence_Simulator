"""Server-origin review tests, mock source fixtures; no native inference."""
from copy import deepcopy
import hashlib
import pytest
from backend.nis.agent.orchestration import project_intake as intake
from backend.tests.test_reference_design import fixture_request
from backend.tests.test_reference_reasoner import complete_design


def prepared_value():
    prepared = intake.prepare_reference_design(fixture_request())
    proposal = intake.ReferenceDesignProposal.model_validate(complete_design(prepared)).model_dump(mode='json')
    binding = {'project_id': prepared['project_id'], 'design_id': 'design-test', 'revision': 1,
               'source_sha256': prepared['source_sha256'], 'request_sha256': prepared['request_sha256'],
               'proposal_sha256': intake._reference_digest(proposal)}
    prepared['value_origin_binding'] = binding
    return prepared, proposal, binding


def test_primary_review_is_explicit_and_binds_project_source_wire():
    prepared, proposal, binding = prepared_value()
    row = next(row for row in proposal['communication'] if row['role'] == 'MEASUREMENT')
    row['role'] = 'FEEDBACK'  # Deliberately wrong model label; user chooses primary.
    binding['proposal_sha256'] = intake._reference_digest(proposal)
    normalized, receipt = intake.reference_value_origin_review(prepared, proposal,
        [{'communication_id':row['id'], 'action':'PRIMARY_MEASUREMENT'}], [], binding)
    saved = next(item for item in normalized['communication'] if item['id'] == row['id'])
    assert saved['role'] == 'MEASUREMENT'
    assert saved['value_origin_ref'].startswith('measurement:')
    assert receipt['entries'][0]['previous_role'] == 'FEEDBACK'
    assert intake._reference_value_origin_receipt_entries(prepared, normalized, receipt)
    altered = deepcopy(normalized); altered['communication'][0]['encoding']['unit'] = '__different__'
    with pytest.raises(ValueError):
        intake._reference_value_origin_receipt_entries(prepared, altered, receipt)
    wrong = deepcopy(prepared); wrong['value_origin_binding']['project_id'] = 'another-project'
    with pytest.raises(ValueError):
        intake._reference_value_origin_receipt_entries(wrong, normalized, receipt)


def test_additional_channel_requires_literal_human_source_and_binds_wire():
    prepared, proposal, binding = prepared_value()
    row = next(row for row in proposal['communication'] if row['role'] == 'MEASUREMENT')
    row['role'] = 'STATUS'
    binding['proposal_sha256'] = intake._reference_digest(proposal)
    text = 'Separate health output is explicitly described by the reviewer.'
    source = {'id':'human-source','name':'Reviewer clarification','role':'USER_CLARIFICATION',
              'text':text,'source_sha256':hashlib.sha256(text.encode()).hexdigest(),
              'allowed_fields':['communication']}
    decision = {'communication_id':row['id'], 'action':'CONFIRM_ADDITIONAL',
                'reference_source_id':source['id'], 'source_quote':text}
    normalized, receipt = intake.reference_value_origin_review(prepared, proposal, [decision], [source], binding)
    assert intake._reference_value_origin_receipt_entries(prepared, normalized, receipt)
    forged = deepcopy(receipt); forged['review_sources'][0]['text'] += '!'
    with pytest.raises(ValueError):
        intake._reference_value_origin_receipt_entries(prepared, normalized, forged)
    bad = {**decision, 'source_quote':'not present'}
    with pytest.raises(ValueError):
        intake.reference_value_origin_review(prepared, proposal, [bad], [source], binding)


def test_unselected_source_cannot_authorize_extra_channel_and_unknown_remains_open():
    prepared, proposal, binding = prepared_value()
    row = next(item for item in proposal['communication'] if item['role'] == 'FEEDBACK')
    normalized, receipt = intake.reference_value_origin_review(prepared, proposal, [], [], binding)
    assert next(item for item in normalized['communication'] if item['id'] == row['id'])['value_origin_ref'] is None
    assert receipt['entries'] == []
    with pytest.raises(ValueError):
        intake.reference_value_origin_review(prepared, proposal,
            [{'communication_id':row['id'],'action':'CONFIRM_ADDITIONAL',
              'reference_source_id':'missing','source_quote':'anything'}], [], binding)


def test_existing_command_and_function_origins_bind_values_not_free_role():
    from backend.nis.agent.orchestration.project_intake import (reference_existing_nonmeasurement_origins,
        reference_unambiguous_existing_origin, validate_reference_value_origin)
    devices = {'c':{'id':'c','name':'Controller','kind':'CONTROLLER'},
               'a':{'id':'a','name':'Actuator','kind':'ACTUATOR','owner_device_id':'c'}}
    definition = {'length_bits':8,'data_type':'unsigned','unit':'code','factor':1,
                  'semantic':{'semantic_type':'ENUM'},'data':{'enum_values':{'0':'Off','1':'On'}}}
    commands = [{'device_id':'a','definition':definition}]
    dependency = {'id':'dep','producer_fact_id':'function-a','consumer_fact_ids':['function-b'],
                  'executor_device_id':'c','encoding':definition}
    catalog = {'measurements':[], 'confirmed_commands':{}}
    identity = {'project_id':'project','source_sha256':'a'*64,'request_sha256':'b'*64}
    values = reference_existing_nonmeasurement_origins('c',devices,commands,[dependency],catalog,**identity)
    command_ref = next(k for k,v in values.items() if v['kind']=='COMMAND')
    function_ref = next(k for k,v in values.items() if v['kind']=='FUNCTION_OUTPUT')
    item = {'id':'command','producer_device_id':'c','consumer_device_ids':['a'],
            'role':'COMMAND','value_origin_ref':None,'encoding':deepcopy(definition)}
    assert reference_unambiguous_existing_origin(item,devices,[],commands,[dependency],catalog,**identity) == command_ref
    item['value_origin_ref'] = command_ref
    assert validate_reference_value_origin(item,devices,[],commands,[dependency],catalog,**identity)
    bad = deepcopy(item);bad['role']='FEEDBACK'
    with pytest.raises(ValueError):
        validate_reference_value_origin(bad,devices,[],commands,[dependency],catalog,**identity)
    bad = deepcopy(item);bad['encoding']['unit']='percent'
    with pytest.raises(ValueError):
        validate_reference_value_origin(bad,devices,[],commands,[dependency],catalog,**identity)
    function = {'id':'output','producer_device_id':'c','consumer_device_ids':['a'],
                'producer_fact_id':'function-a','consumer_fact_ids':['function-b'],
                'role':'FUNCTION_OUTPUT','value_origin_ref':function_ref,'encoding':deepcopy(definition)}
    assert validate_reference_value_origin(function,devices,[],commands,[dependency],catalog,**identity)
    function['consumer_fact_ids']=['other']
    with pytest.raises(ValueError):
        validate_reference_value_origin(function,devices,[],commands,[dependency],catalog,**identity)


def test_feedback_without_user_source_does_not_inherit_input_command():
    from backend.nis.agent.orchestration.project_intake import reference_unambiguous_existing_origin
    devices = {'c':{'id':'c','name':'C','kind':'CONTROLLER'}, 'a':{'id':'a','name':'A','kind':'ACTUATOR'}}
    row = {'producer_device_id':'a','consumer_device_ids':['c'], 'role':'FEEDBACK', 'value_origin_ref':None}
    assert reference_unambiguous_existing_origin(row, devices, [], [], [], {'measurements':[]},
        project_id='p',source_sha256='a'*64,request_sha256='b'*64) is None


def test_legacy_origin_review_normalizes_before_receipt_and_final_revalidation():
    prepared, proposal, binding = prepared_value()
    for row in proposal['communication']:
        row['value_origin_ref'] = None
    binding['proposal_sha256'] = intake._reference_digest(proposal)
    original_digest = intake._reference_digest(proposal)
    feedback = next(row for row in proposal['communication'] if row['role'] == 'FEEDBACK')
    text = 'The reviewer explicitly confirms the independent actuator feedback output.'
    source = {'id':'human-feedback','name':'Feedback clarification','role':'USER_CLARIFICATION',
              'text':text,'source_sha256':hashlib.sha256(text.encode()).hexdigest(),
              'allowed_fields':['communication']}
    decision = {'communication_id':feedback['id'], 'action':'CONFIRM_ADDITIONAL',
                'reference_source_id':source['id'], 'source_quote':text}
    normalized, receipt = intake.reference_value_origin_review(prepared, proposal, [decision], [source], binding)
    assert intake._reference_digest(proposal) == original_digest
    assert receipt['binding']['proposal_sha256'] == original_digest
    assert all(row['value_origin_ref'] for row in normalized['communication'])
    checked = intake.validate_reference_design(normalized, prepared, value_origin_review=receipt)
    assert not [item for item in checked['proposal']['unresolved'] if item['code'] == 'REFERENCE_VALUE_ORIGIN_UNKNOWN']
    assert receipt['accepted_proposal_sha256'] == intake._reference_digest(checked['proposal'])
