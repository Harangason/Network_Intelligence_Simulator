"""Actual isolated SQL draft/review/readback; mocked planning, never native evidence."""
from copy import deepcopy
import hashlib
import json
from uuid import uuid4
import pytest
from backend.nis.agent.api.tool_contract import Permission
from backend.nis.agent.tools.runtime import ToolAuthority, execute
from backend.nis.agent.tools import project_draft as drafts, conversation
from backend.nis.agent.orchestration import project_intake as intake
from backend.nis.agent.orchestration.local_reasoner import LocalEngineeringReasoner
from backend.tests.test_reference_design import fixture_request
from backend.tests.test_reference_reasoner import complete_design

def call(authority, handler, arguments=None):
    return execute(authority, handler.__name__, Permission.GENERATE_PROPOSAL, arguments or {}, handler)

@pytest.fixture
def planned(monkeypatch,request):
    with_status=getattr(request,'param',False)
    async def unit_plan(_self, prepared):
        proposal=complete_design(prepared)
        if with_status:
            facts={row['name']:key for key,row in prepared['facts'].items()}
            status={'length_bits':4,'data_type':'unsigned','unit':'code','factor':1,'min_value':0,'max_value':15,
                'semantic':{'semantic_type':'STATE','meaning':'Controller operating state'},
                'data':{'enum_values':{'OFF':0,'INIT':1,'READY':2,'ACTIVE':3,'DEGRADED':4,'ERROR':5},
                    'invalid_raw':[15],'reserved_raw':list(range(6,15)),'default_value':0}}
            proposal['communication'].append({'id':'state','producer_device_id':'C','consumer_device_ids':['A'],
                'producer_fact_id':facts['Diagnose'],'source_port_id':'PC','consumer_port_ids':['PA'],'scope':'LOCAL_IO',
                'role':'STATUS','signal_name':'ControllerState','encoding':status,'transmission_mode':'CYCLIC',
                'cycle_ms':100,'rationale':'Explicit test reviewer output, not model inference'})
        proposal=intake.ReferenceDesignProposal.model_validate(proposal).model_dump(mode='json')
        devices={row['id']:row for row in proposal['devices']}
        for row in proposal['communication']:
            if row['role']=='MEASUREMENT':
                row['value_origin_ref']=intake.reference_primary_measurement_origin(row['producer_device_id'],devices,
                    proposal['measurements'],prepared['catalog'],project_id=prepared['project_id'],
                    source_sha256=prepared['source_sha256'],request_sha256=prepared['request_sha256'])
            elif row['role']=='COMMAND':
                options=intake.reference_existing_nonmeasurement_origins(row['producer_device_id'],devices,
                    proposal['commands'],[],prepared['catalog'],project_id=prepared['project_id'],
                    source_sha256=prepared['source_sha256'],request_sha256=prepared['request_sha256'])
                row['value_origin_ref']=next(key for key,value in options.items() if value.get('target_id') in row['consumer_device_ids'])
        return intake.validate_reference_design(proposal,prepared)
    monkeypatch.setattr(LocalEngineeringReasoner,'plan_reference_design',unit_plan)
    authority=ToolAuthority('origin-service-'+uuid4().hex,'test-human')
    request={**fixture_request(),'source_request_id':uuid4().hex}
    result=call(authority,drafts.generate_reference_design,request)
    assert result.success,result.findings
    record=result.data
    assert any(row['code']=='REFERENCE_VALUE_ORIGIN_UNKNOWN' and row['target_ref']=='request' for row in record['proposal']['unresolved'])
    text='The actuator explicitly reports its local open/close request state to its controller.'
    source={'id':'review-request-state','name':'Explicit test reviewer source','role':'USER_CLARIFICATION',
        'text':text,'source_sha256':hashlib.sha256(text.encode()).hexdigest(),'allowed_fields':['communication']}
    arguments={**{key:record[key] for key in ('design_id','revision','request_sha256')},
        'value_origin_decisions':[{'communication_id':'request','action':'CONFIRM_ADDITIONAL','reference_source_id':source['id'],'source_quote':text}],
        'value_origin_sources':[source]}
    if with_status:
        text='The controller explicitly sends its OFF/INIT/READY/ACTIVE/DEGRADED/ERROR operating state to the actuator every 100 ms using the reviewed four-bit state encoding.'
        source={'id':'review-controller-state','name':'Explicit test status source','role':'USER_CLARIFICATION',
            'text':text,'source_sha256':hashlib.sha256(text.encode()).hexdigest(),'allowed_fields':['communication']}
        arguments['value_origin_sources'].append(source)
        arguments['value_origin_decisions'].append({'communication_id':'state','action':'CONFIRM_ADDITIONAL','reference_source_id':source['id'],'source_quote':text})
    return authority,request,record,arguments

def marker(record):
    keys=['schema_version','design_id','revision','request_sha256','source_sha256','status','proposal','fact_id_map','decision_evidence','protected_fields','value_origin_review']
    return drafts.REFERENCE_DESIGN_MARKER+json.dumps({key:record[key] for key in keys},ensure_ascii=False)

def test_review_persists_exact_origin_and_replays_then_revalidates_current_marker(planned):
    authority,request,record,arguments=planned
    assert not call(authority,drafts.accept_reference_design,{key:record[key] for key in ('design_id','revision','request_sha256')}).success
    accepted=call(authority,drafts.accept_reference_design,arguments)
    assert accepted.success,accepted.findings
    value=accepted.data
    assert value['status']=='ACCEPTED' and value['revision']==record['revision']+1
    assert value['value_origin_review']['review_sources']==arguments['value_origin_sources']
    row=next(row for row in value['proposal']['communication'] if row['id']=='request')
    assert row['value_origin_ref'].startswith('review:')
    assert call(authority,drafts.accept_reference_design,arguments).data==value
    saved=call(authority,lambda _:drafts.inspect_reference_design()).data
    assert saved==value
    readback=call(authority,lambda _:drafts.reference_design_for_prompt(request['prompt']+'\n'+marker(saved)))
    assert readback.success,readback.findings
    assert readback.data['value_origin_review']==value['value_origin_review']
    altered=deepcopy(value);altered['value_origin_review']['review_sources'][0]['text']+=' changed'
    assert not call(authority,lambda _:drafts.reference_design_for_prompt(request['prompt']+'\n'+marker(altered))).success
    changed=deepcopy(arguments);changed['value_origin_decisions'][0]['action']='DISCARD'
    assert not call(authority,drafts.accept_reference_design,changed).success
    assert not call(ToolAuthority('foreign-'+uuid4().hex,'test-human'),drafts.accept_reference_design,arguments).success

@pytest.mark.parametrize('corruption',['source_hash','source_quote','revision','request','foreign_row','source_role'])
def test_origin_decision_cannot_cross_source_revision_or_row(planned,corruption):
    authority,_request,record,args=planned;args=deepcopy(args)
    if corruption=='source_hash':args['value_origin_sources'][0]['source_sha256']='0'*64
    elif corruption=='source_quote':args['value_origin_decisions'][0]['source_quote']='absent from source'
    elif corruption=='revision':args['revision']+=10
    elif corruption=='request':args['request_sha256']='0'*64
    elif corruption=='foreign_row':args['value_origin_decisions'][0]['communication_id']='foreign'
    else:args['value_origin_sources'][0]['role']='REFERENCE_SUPPLEMENT'
    rejected=call(authority,drafts.accept_reference_design,args)
    assert not rejected.success
    assert call(authority,lambda _:drafts.inspect_reference_design()).data==record

def test_legacy_accepted_draft_is_readable_but_needs_explicit_origin_rereview(planned):
    authority,request,record,args=planned
    def legacy(_):
        state=conversation.read();state['engineering_draft']['reference_design']['status']='ACCEPTED'
        conversation.write(state);return drafts.inspect_reference_design()
    observed=call(authority,legacy)
    assert observed.success and observed.data['value_origin_review_required'] is True
    assert not call(authority,lambda _:drafts.reference_design_for_prompt(request['prompt']+'\n'+marker({**record,'status':'ACCEPTED','value_origin_review':None}))).success
    accepted=call(authority,drafts.accept_reference_design,args)
    assert accepted.success,accepted.findings
    assert accepted.data.get('value_origin_review_required') is None
    assert accepted.data['value_origin_review']['entries']

@pytest.mark.parametrize('planned',[True],indirect=True)
def test_reviewed_origin_survives_normal_proposal_review_apply_and_sql_reload(planned):
    from backend.nis.agent.tools import wizard_generation,proposal_service,model
    authority,request,_record,args=planned
    accepted=call(authority,drafts.accept_reference_design,args)
    assert accepted.success,accepted.findings
    record=accepted.data
    prompt=request['prompt']+'\n'+marker(record)
    generated=call(authority,wizard_generation.generate,{'prompt':prompt})
    assert generated.success,generated.findings
    proposed=generated.data
    checked=call(authority,lambda _:proposal_service.validate(proposed['proposal_id']))
    assert checked.success,checked.findings
    assert checked.data['status']=='VALIDATED',checked.data.get('validation_result')
    approved=call(authority,lambda _:proposal_service.review(checked.data['proposal_id'],revision=checked.data['revision'],decision='approve',actor='test-human',trace_id=uuid4().hex))
    assert approved.success,approved.findings
    applied=call(authority,lambda _:proposal_service.apply(approved.data['proposal_id'],actor='test-human',trace_id=uuid4().hex))
    assert applied.success,applied.findings
    assert applied.data['status']=='APPLIED'
    saved=call(authority,lambda _:{kind:model.objects(kind) for kind in ('Message','Signal')})
    assert saved.success,saved.findings
    expected={row['id']:row for row in record['proposal']['communication']}
    receipt_hash=intake._reference_digest(record['value_origin_review'])
    for kind in ('Message','Signal'):
        assert len(saved.data[kind])==len(expected)
        for item in saved.data[kind]:
            stamp=item['configuration']['reference_design']
            assert stamp['value_origin_ref']==expected[stamp['communication_id']]['value_origin_ref']
            assert stamp['value_origin_review_sha256']==receipt_hash
    # This proves actual isolated model persistence, never simulation/native PASS.
